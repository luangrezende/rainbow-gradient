"""Canal dos workers que o app abre: uma mensagem JSON por linha no stdout; comandos por linha no stdin.

Contrato lido por `WorkerSession` no desktop: mudar um campo exige subir `PROTOCOL_VERSION` nos dois lados.
Comandos: `stop` (ou fim do stdin) encerra; `save <arquivo.State>` salva a largada no jogo (só na prévia).
"""

from __future__ import annotations

import base64
import json
import queue
import statistics
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, TextIO

import cv2
import numpy as np

from snes_gym.bridge.link import Frame

PROTOCOL_VERSION = 2


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def png_b64(image: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("falha ao codificar PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def rgb_png(pixels: np.ndarray) -> str:
    return png_b64(cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR))


def rgb_png_bytes(pixels: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 1])
    if not ok:
        raise RuntimeError("falha ao codificar PNG")
    return buf.tobytes()


def stacked_png(obs: np.ndarray, grayscale: bool) -> str:
    """(C, H, W) uint8 -> quadros lado a lado, do mais antigo ao atual."""
    if grayscale:
        return png_b64(np.ascontiguousarray(np.concatenate(list(obs), axis=1)))
    frames = [obs[i : i + 3].transpose(1, 2, 0) for i in range(0, obs.shape[0], 3)]
    return rgb_png(np.ascontiguousarray(np.concatenate(frames, axis=1)))


class WorkerChannel:
    def __init__(self, out: TextIO | None = None, inp: TextIO | None = None) -> None:
        if out is None and hasattr(sys.stdout, "reconfigure"):
            # o app lê UTF-8; sem isso o Windows escreve na página de código do console
            sys.stdout.reconfigure(encoding="utf-8")
        self._out = out or sys.stdout
        self._in = inp or sys.stdin
        self.stop = threading.Event()
        self.commands: queue.Queue[str] = queue.Queue()

    def emit(self, payload: dict[str, Any]) -> None:
        self._out.write(json.dumps({"v": PROTOCOL_VERSION, **payload}, ensure_ascii=False) + "\n")
        self._out.flush()

    def error(self, message: str) -> None:
        self.emit({"type": "error", "message": message})

    def listen(self) -> None:
        threading.Thread(target=self._watch_input, daemon=True).start()

    def _watch_input(self) -> None:
        for line in self._in:
            text = line.strip()
            if text == "stop":
                break
            if text:
                self.commands.put(text)
        self.stop.set()

    def next_command(self) -> str | None:
        try:
            return self.commands.get_nowait()
        except queue.Empty:
            return None


class Throttle:
    """Limita a taxa de mensagens de frame; o laço do emulador segue na velocidade dele."""

    def __init__(self, fps: int, clock: Callable[[], float] = time.perf_counter) -> None:
        self._interval = 1.0 / max(1, fps)
        self._clock = clock
        self._last = float("-inf")

    def ready(self, force: bool = False) -> bool:
        now = self._clock()
        if not force and now - self._last < self._interval:
            return False
        self._last = now
        return True


class RttWindow:
    """p50/p95 da ida e volta de um STEP com o frame, nos últimos passos."""

    def __init__(self, size: int = 120) -> None:
        self._values: deque[float] = deque(maxlen=size)

    def add(self, rtt_ms: float) -> None:
        self._values.append(rtt_ms)

    def summary(self) -> tuple[float, float]:
        if not self._values:
            return 0.0, 0.0
        values = list(self._values)
        return statistics.median(values), percentile(values, 0.95)


def frame_message(
    frame: Frame, obs: np.ndarray, grayscale: bool, steps: int, rtt: RttWindow
) -> dict[str, Any]:
    p50, p95 = rtt.summary()
    return {
        "type": "frame",
        "emu_frame": frame.emu_frame,
        "lagged": frame.lagged,
        "rtt_ms_p50": round(p50, 2),
        "rtt_ms_p95": round(p95, 2),
        "raw_size": [int(frame.pixels.shape[1]), int(frame.pixels.shape[0])],
        "raw_png": rgb_png(frame.pixels),
        "net_shape": list(obs.shape),
        "net_png": stacked_png(obs, grayscale),
        "steps": steps,
    }
