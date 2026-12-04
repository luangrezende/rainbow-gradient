"""Servidor local do overlay: a página para o Browser Source do OBS, o estado em JSON, o fluxo SSE, o vídeo e a
faixa com os emuladores do treino em andamento.

Só escuta em 127.0.0.1. Nenhum caminho do pedido vira arquivo."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any
from urllib.parse import urlsplit

import cv2
import numpy as np

from snes_gym.live.board import LiveBoard
from snes_gym.training.screens import ScreenReader, strip

TILE = (128, 112)
GAP = 8
STRIP_TILES = 5
JPEG = [cv2.IMWRITE_JPEG_QUALITY, 92, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444]


def overlay_page() -> bytes:
    return resources.files("snes_gym.live").joinpath("overlay.html").read_bytes()


def send_parts(
    handler: BaseHTTPRequestHandler,
    wait: Callable[[int, float], tuple[int, bytes]],
    kind: str,
    closing: threading.Event,
) -> None:
    """Uma imagem nova por parte de um multipart/x-mixed-replace, até o cliente sair ou o servidor fechar."""
    handler.send_response(200)
    handler.send_header("Content-Type", "multipart/x-mixed-replace; boundary=quadro")
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    seen = 0
    try:
        while not closing.is_set():
            seq, image = wait(seen, 2.0)
            if seq == seen or not image:
                continue
            seen = seq
            head = f"--quadro\r\nContent-Type: {kind}\r\nContent-Length: {len(image)}\r\n\r\n"
            handler.wfile.write(head.encode("ascii") + image + b"\r\n")
            handler.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        return


class TrainingStrip:
    """Uma faixa JPEG por quadro novo do treino, montada uma vez e entregue a todos os clientes."""

    def __init__(
        self, game_id: str, fps: float = 120.0, compose: Callable[[np.ndarray], np.ndarray] | None = None
    ) -> None:
        self.reader = ScreenReader(game_id)
        self.compose = compose or (lambda frames: strip(frames[:STRIP_TILES], TILE, GAP))
        self.interval = 1.0 / fps
        self.cond = threading.Condition()
        self.seq, self.png = 0, b""

    def run(self, closing: threading.Event) -> None:
        seen = -1
        while not closing.is_set():
            started = time.monotonic()
            found = self.reader.read(after=seen)
            if found is not None:
                seen = found[0]
                rgb = self.compose(found[1])
                ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), JPEG)
                if ok:
                    with self.cond:
                        self.seq, self.png = self.seq + 1, buf.tobytes()
                        self.cond.notify_all()
            closing.wait(max(0.0, self.interval - (time.monotonic() - started)))
        self.reader.close()

    def wait(self, seen: int, timeout: float) -> tuple[int, bytes]:
        with self.cond:
            self.cond.wait_for(lambda: self.seq != seen, timeout)
            return self.seq, self.png


class OverlayServer:
    def __init__(self, board: LiveBoard, port: int = 18765, fps: int = 20) -> None:
        self.board = board
        self.strip = TrainingStrip(board.game.id)
        self.interval = 1.0 / max(1, fps)
        self.closing = threading.Event()
        self._http = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self._http.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self._http.server_address[1])

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> OverlayServer:
        self._thread = threading.Thread(target=self._http.serve_forever, daemon=True)
        self._thread.start()
        threading.Thread(
            target=self.strip.run, args=(self.closing,), name="training-strip", daemon=True
        ).start()
        return self

    def stop(self) -> None:
        self.closing.set()
        self._http.shutdown()
        self._http.server_close()

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:  # noqa: N802
                path = urlsplit(self.path).path
                if path == "/":
                    self._send(200, "text/html; charset=utf-8", overlay_page())
                elif path == "/state":
                    _, state = server.board.snapshot()
                    self._send(200, "application/json", json.dumps(state).encode("utf-8"))
                elif path == "/events":
                    self._stream()
                elif path == "/video":
                    send_parts(self, server.board.wait_video, "image/png", server.closing)
                elif path == "/treino":
                    send_parts(self, server.strip.wait, "image/jpeg", server.closing)
                else:
                    self._send(404, "text/plain; charset=utf-8", b"nada aqui")

            def _send(self, status: int, kind: str, body: bytes) -> None:
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _stream(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                seen = -1
                try:
                    while not server.closing.is_set():
                        started = time.monotonic()
                        version, state = server.board.wait(seen, timeout=2.0)
                        if version == seen:
                            self.wfile.write(b": ping\n\n")
                        else:
                            seen = version
                            self.wfile.write(b"data: " + json.dumps(state).encode("utf-8") + b"\n\n")
                        self.wfile.flush()
                        rest = server.interval - (time.monotonic() - started)
                        if rest > 0:
                            time.sleep(rest)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return

        return Handler
