from __future__ import annotations

import contextlib
import mmap
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

from snes_gym.bridge import protocol as p

LOOPBACK = "127.0.0.1"


class LinkError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Frame:
    pixels: np.ndarray
    emu_frame: int
    lagged: bool


def decode_png(data: bytes) -> np.ndarray:
    """PNG do BizHawk -> RGB uint8 (H, W, 3)."""
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise LinkError("screenshot não é um PNG válido")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def read_named_memory(name: str, size: int) -> bytes:
    """Memória nomeada que o EmuHawk cria com --mmf."""
    if size <= 0:
        raise LinkError("o Lua não gravou screenshot")
    with mmap.mmap(-1, size, tagname=name, access=mmap.ACCESS_READ) as view:
        return view[:size]


class BizHawkLink:
    """Servidor que o EmuHawk procura ao abrir (--socket-ip/--socket-port): precisa estar escutando antes.

    Fecha sempre mandando QUIT primeiro: o ReceiveString do BizHawk 2.11 não trata conexão fechada no prefixo de
    tamanho e pode prender o EmuHawk num laço.
    """

    def __init__(
        self,
        mmf_name: str = "",
        timeout_s: float = 10.0,
        frame_reader: Callable[[int], bytes] | None = None,
    ) -> None:
        self._listener = socket.create_server((LOOPBACK, 0), backlog=1)
        self.port: int = self._listener.getsockname()[1]
        self.mmf_name = mmf_name
        self.timeout_s = timeout_s
        self._conn: socket.socket | None = None
        self._decoder = p.FrameDecoder()
        self._pending: list[str] = []
        self._next_id = 1
        self._read_frame = frame_reader or (lambda size: read_named_memory(mmf_name, size))
        self.hello: p.Hello | None = None
        self.last_rtt_ms = 0.0

    def accept(self, timeout_s: float = 60.0) -> p.Hello:
        self._listener.settimeout(timeout_s)
        try:
            conn, addr = self._listener.accept()
        except TimeoutError as exc:
            raise LinkError("o EmuHawk não conectou a tempo") from exc
        if addr[0] != LOOPBACK:
            conn.close()
            raise LinkError(f"conexão recusada de {addr[0]}")
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        conn.settimeout(self.timeout_s)
        self._conn = conn
        self.hello = p.parse_hello(self._receive())
        return self.hello

    def _receive(self) -> str:
        if self._conn is None:
            raise LinkError("sem conexão")
        while not self._pending:
            try:
                chunk = self._conn.recv(65536)
            except TimeoutError as exc:
                raise LinkError("timeout esperando o Lua") from exc
            except OSError as exc:
                raise LinkError(f"conexão com o EmuHawk caiu: {exc}") from exc
            if not chunk:
                raise LinkError("o EmuHawk fechou a conexão")
            self._pending.extend(self._decoder.feed(chunk))
        return self._pending.pop(0)

    def _request(self, build: Callable[[int], str]) -> p.StepReply | str:
        if self._conn is None:
            raise LinkError("sem conexão")
        rid = self._next_id
        self._next_id += 1
        start = time.perf_counter()
        try:
            self._conn.sendall(p.frame(build(rid)))
        except OSError as exc:
            raise LinkError(f"conexão com o EmuHawk caiu: {exc}") from exc
        reply = p.parse_reply(self._receive(), rid)
        self.last_rtt_ms = (time.perf_counter() - start) * 1000
        return reply

    def _frame(self, reply: p.StepReply) -> Frame:
        return Frame(decode_png(self._read_frame(reply.shot_bytes)), reply.emu_frame, reply.lagged)

    def step(self, buttons: dict[str, bool], repeat: int = 1) -> Frame:
        """Aplica os botões na porta da IA por `repeat` frames e devolve o frame final."""
        mask = p.encode_buttons(buttons)
        reply = self._request(lambda rid: p.step_command(rid, mask, repeat, True))
        assert isinstance(reply, p.StepReply)
        return self._frame(reply)

    def load_state(self, path: str) -> Frame:
        if " " in path:
            raise LinkError("caminho de savestate não pode ter espaço (protocolo separado por espaço)")
        reply = self._request(lambda rid: f"LOAD {rid} {path}")
        assert isinstance(reply, p.StepReply)
        return self._frame(reply)

    def save_state(self, path: str) -> None:
        if " " in path:
            raise LinkError("caminho de savestate não pode ter espaço (protocolo separado por espaço)")
        self._request(lambda rid: f"SAVE {rid} {path}")

    def read_memory(self, fields: list[tuple[str, int, str]]) -> list[float]:
        """Somente leitura, vários endereços num pedido (domínio, endereço, tipo)."""
        if not fields:
            return []
        reply = self._request(lambda rid: p.read_command(rid, fields))
        assert isinstance(reply, str)
        values = [float(v) for v in reply.split(" ")]
        if len(values) != len(fields):
            raise LinkError(f"READ devolveu {len(values)} valores, esperava {len(fields)}")
        return values

    def dump_memory(self, domain: str, address: int, length: int, chunk: int = 0x8000) -> bytes:
        """Bloco de RAM em pedaços, somente leitura, para achar e conferir endereços."""
        out = bytearray()
        for start in range(address, address + length, chunk):
            n = min(chunk, address + length - start)
            reply = self._request(lambda rid, s=start, k=n: f"DUMP {rid} {domain} {s} {k}")
            assert isinstance(reply, str)
            data = bytes.fromhex(reply)
            if len(data) != n:
                raise LinkError(f"DUMP devolveu {len(data)} bytes, esperava {n}")
            out += data
        return bytes(out)

    def set_speed(self, percent: int) -> None:
        self._request(lambda rid: f"SPEED {rid} {int(percent)}")

    def close(self) -> None:
        if self._conn is not None:
            with contextlib.suppress(LinkError, OSError, p.ProtocolError):
                self._request(lambda rid: f"QUIT {rid}")
            self._conn.close()
            self._conn = None
        self._listener.close()
