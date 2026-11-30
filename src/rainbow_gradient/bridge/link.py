from __future__ import annotations

import contextlib
import mmap
import socket
import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

from rainbow_gradient.bridge import protocol as p
from rainbow_gradient.core.contracts import ControllerCommand, Frame

LOOPBACK = "127.0.0.1"


class LinkError(RuntimeError):
    pass


def decode_png(data: bytes) -> np.ndarray:
    """PNG do BizHawk -> RGB uint8 (H, W, 3)."""
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise LinkError("screenshot não é um PNG válido")
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


class NamedMemory:
    """Lê a memória nomeada que o EmuHawk cria com --mmf (MemoryMappedFile.CreateOrOpen do .NET)."""

    def __init__(self, name: str) -> None:
        self.name = name

    def read(self, size: int) -> bytes:
        if size <= 0:
            raise LinkError("o Lua não gravou screenshot")
        with mmap.mmap(-1, size, tagname=self.name, access=mmap.ACCESS_READ) as view:
            return view[:size]


@dataclass(slots=True)
class LinkStats:
    requests: int = 0
    timeouts: int = 0
    last_rtt_ms: float = 0.0
    last_step_rtt_ms: float = 0.0


class BizHawkLink:
    """Servidor que o EmuHawk procura ao abrir (--socket-ip/--socket-port): precisa estar escutando antes.

    Fecha sempre mandando QUIT primeiro: o ReceiveString do BizHawk 2.11 não trata conexão fechada no prefixo e
    pode prender o EmuHawk num laço.
    """

    def __init__(
        self,
        port: int = 0,
        mmf_name: str = "",
        timeout_s: float = 10.0,
        frame_reader: Callable[[int], bytes] | None = None,
    ) -> None:
        self._listener = socket.create_server((LOOPBACK, port), backlog=1)
        self.port: int = self._listener.getsockname()[1]
        self.mmf_name = mmf_name
        self.timeout_s = timeout_s
        self._conn: socket.socket | None = None
        self._decoder = p.FrameDecoder()
        self._pending: list[str] = []
        self._next_id = 1
        self._read_frame = frame_reader or NamedMemory(mmf_name).read
        self._frame_seq = 0
        self.hello: p.Hello | None = None
        self.stats = LinkStats()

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
        if self._pending:
            return self._pending.pop(0)
        if self._conn is None:
            raise LinkError("sem conexão")
        while not self._pending:
            try:
                chunk = self._conn.recv(65536)
            except TimeoutError as exc:
                self.stats.timeouts += 1
                raise LinkError("timeout esperando o Lua") from exc
            if not chunk:
                raise LinkError("o EmuHawk fechou a conexão")
            self._pending.extend(self._decoder.feed(chunk))
        return self._pending.pop(0)

    def _request(self, build: Callable[[int], str]) -> p.StepReply | p.InputReply | str:
        if self._conn is None:
            raise LinkError("sem conexão")
        rid = self._next_id
        self._next_id += 1
        start = time.perf_counter()
        self._conn.sendall(p.frame(build(rid)))
        reply = p.parse_reply(self._receive(), rid)
        self.stats.requests += 1
        self.stats.last_rtt_ms = (time.perf_counter() - start) * 1000
        return reply

    def _frame(self, size: int, emu_frame: int, lagged: bool) -> Frame:
        self._frame_seq += 1
        pixels = decode_png(self._read_frame(size))
        return Frame(pixels, self._frame_seq, emu_frame, lagged, time.perf_counter_ns())

    @property
    def layout(self) -> tuple[str, ...]:
        return p.layout_for(self.hello.system_id if self.hello else "")

    def step(self, command: ControllerCommand, repeat: int = 1) -> tuple[Frame, p.StepReply]:
        if self.hello and command.player != self.hello.player:
            raise LinkError(f"comando para P{command.player}, mas a ponte controla P{self.hello.player}")
        mask = p.encode_buttons(command.buttons, self.layout)
        x, y = command.axes.get("X Axis", 0), command.axes.get("Y Axis", 0)
        reply = self._request(lambda rid: p.step_command(rid, mask, x, y, repeat, True))
        self.stats.last_step_rtt_ms = self.stats.last_rtt_ms
        assert isinstance(reply, p.StepReply)
        return self._frame(reply.shot_bytes, reply.emu_frame, reply.lagged), reply

    def observe(self, port: int) -> tuple[Frame, ControllerCommand, p.InputReply]:
        reply = self._request(lambda rid: p.observe_command(rid, port))
        assert isinstance(reply, p.InputReply)
        frame = self._frame(reply.shot_bytes, reply.emu_frame, reply.lagged)
        human = ControllerCommand(
            port, p.decode_buttons(reply.mask, self.layout), {"X Axis": reply.x, "Y Axis": reply.y}
        )
        return frame, human, reply

    def load_state(self, path: str) -> Frame:
        if " " in path:
            raise LinkError("caminho de savestate não pode ter espaço (protocolo separado por espaço)")
        reply = self._request(lambda rid: f"LOAD {rid} {path}")
        assert isinstance(reply, p.StepReply)
        return self._frame(reply.shot_bytes, reply.emu_frame, False)

    def save_state(self, path: str) -> None:
        if " " in path:
            raise LinkError("caminho de savestate não pode ter espaço (protocolo separado por espaço)")
        self._request(lambda rid: f"SAVE {rid} {path}")

    def read_memory(self, domain: str, address: int, kind: str) -> float:
        reply = self._request(lambda rid: f"READ {rid} {domain} {address} {kind}")
        assert isinstance(reply, str)
        return float(reply)

    def dump_memory(self, domain: str, address: int, length: int, chunk: int = 0x4000) -> bytes:
        """Lê um bloco de RAM (somente leitura) em pedaços; para descobrir e verificar endereços, nunca para dirigir."""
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

    def set_setup_ports(self, ports: tuple[int, ...]) -> None:
        """Troca as portas comandadas; o Lua só aceita se a instância abriu em modo de preparo."""
        self._request(lambda rid: f"PORTS {rid} {'-'.join(map(str, ports))}")

    def set_speed(self, percent: int) -> None:
        self._request(lambda rid: f"SPEED {rid} {int(percent)}")

    def ping(self) -> int:
        reply = self._request(lambda rid: f"PING {rid}")
        assert isinstance(reply, str)
        return int(reply)

    def close(self) -> None:
        if self._conn is not None:
            with contextlib.suppress(LinkError, OSError, p.ProtocolError):
                self._request(lambda rid: f"QUIT {rid}")
            self._conn.close()
            self._conn = None
        self._listener.close()

    def __enter__(self) -> BizHawkLink:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
