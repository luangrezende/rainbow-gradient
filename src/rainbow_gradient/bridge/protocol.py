"""Protocolo texto entre o Python e src/lua/bridge.lua.

Enquadramento do BizHawk (>= 2.6.2 nos dois sentidos): ``b"<n> " + payload`` com n = bytes do payload em base 10.
Payload ASCII, campos separados por espaço. Frames não passam por aqui: vão pela memória nomeada (comm.mmf*).
"""

from __future__ import annotations

from dataclasses import dataclass

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 1 << 20

SNES_BUTTONS: tuple[str, ...] = (
    "Up",
    "Down",
    "Left",
    "Right",
    "B",
    "A",
    "Y",
    "X",
    "L",
    "R",
    "Select",
    "Start",
)
N64_BUTTONS: tuple[str, ...] = (
    "A",
    "B",
    "Z",
    "R",
    "L",
    "Start",
    "DPad U",
    "DPad D",
    "DPad L",
    "DPad R",
    "C Up",
    "C Down",
    "C Left",
    "C Right",
)
AXIS_MIN, AXIS_MAX = -128, 127

# Mesma ordem das tabelas BUTTONS do bridge.lua: o bit i da máscara é o botão i do layout do console.
BUTTON_LAYOUTS: dict[str, tuple[str, ...]] = {"N64": N64_BUTTONS, "SNES": SNES_BUTTONS}


def layout_for(system_id: str) -> tuple[str, ...]:
    return BUTTON_LAYOUTS.get(system_id, N64_BUTTONS)


class ProtocolError(RuntimeError):
    pass


def frame(payload: str) -> bytes:
    data = payload.encode("ascii")
    if len(data) > MAX_MESSAGE_BYTES:
        raise ProtocolError("mensagem grande demais")
    return f"{len(data)} ".encode("ascii") + data


class FrameDecoder:
    """Separa mensagens de um fluxo TCP que pode chegar fragmentado ou agrupado."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, chunk: bytes) -> list[str]:
        self._buf.extend(chunk)
        out: list[str] = []
        while True:
            space = self._buf.find(b" ")
            if space < 0:
                if len(self._buf) > 12:
                    raise ProtocolError("prefixo de tamanho inválido")
                return out
            head = bytes(self._buf[:space])
            if not head.isdigit():
                raise ProtocolError(f"prefixo de tamanho inválido: {head[:16]!r}")
            size = int(head)
            if size > MAX_MESSAGE_BYTES:
                raise ProtocolError("mensagem grande demais")
            end = space + 1 + size
            if len(self._buf) < end:
                return out
            out.append(self._buf[space + 1 : end].decode("ascii"))
            del self._buf[:end]


def encode_buttons(buttons: dict[str, bool], layout: tuple[str, ...] = N64_BUTTONS) -> int:
    mask = 0
    for name, pressed in buttons.items():
        if name not in layout:
            raise ProtocolError(f"botão desconhecido para este console: {name}")
        if pressed:
            mask |= 1 << layout.index(name)
    return mask


def decode_buttons(mask: int, layout: tuple[str, ...] = N64_BUTTONS) -> dict[str, bool]:
    if mask < 0 or mask >= 1 << len(layout):
        raise ProtocolError(f"máscara fora da faixa: {mask}")
    return {name: bool(mask >> i & 1) for i, name in enumerate(layout)}


def clamp_axis(value: int) -> int:
    if not AXIS_MIN <= value <= AXIS_MAX:
        raise ProtocolError(f"eixo fora da faixa do core: {value}")
    return value


@dataclass(frozen=True, slots=True)
class Hello:
    protocol: int
    player: int
    system_id: str
    rom_hash: str
    emu_frame: int


@dataclass(frozen=True, slots=True)
class StepReply:
    request_id: int
    emu_frame: int
    lagged: bool
    lag_count: int
    shot_bytes: int


@dataclass(frozen=True, slots=True)
class InputReply:
    request_id: int
    emu_frame: int
    lagged: bool
    shot_bytes: int
    mask: int
    x: int
    y: int


def step_command(request_id: int, mask: int, x: int, y: int, repeat: int, shot: bool) -> str:
    if not 1 <= repeat <= 16:
        raise ProtocolError("repeat deve ficar entre 1 e 16")
    return f"STEP {request_id} {mask} {clamp_axis(x)} {clamp_axis(y)} {repeat} {int(shot)}"


def observe_command(request_id: int, player: int) -> str:
    return f"OBSERVE {request_id} {player}"


def _ints(parts: list[str], count: int, kind: str) -> list[int]:
    if len(parts) != count:
        raise ProtocolError(f"{kind}: esperava {count} campos, veio {len(parts)}")
    try:
        return [int(p) for p in parts]
    except ValueError as exc:
        raise ProtocolError(f"{kind}: campo não numérico") from exc


def parse_hello(message: str) -> Hello:
    parts = message.split(" ")
    if len(parts) != 6 or parts[0] != "HELLO":
        raise ProtocolError(f"handshake inesperado: {message[:80]!r}")
    proto, player, emu_frame = int(parts[1]), int(parts[2]), int(parts[5])
    if proto != PROTOCOL_VERSION:
        raise ProtocolError(f"versão do protocolo Lua {proto} != {PROTOCOL_VERSION}")
    return Hello(proto, player, parts[3], parts[4], emu_frame)


def parse_reply(message: str, expected_id: int) -> StepReply | InputReply | str:
    """Devolve StepReply, InputReply ou o texto de VAL. ERR vira ProtocolError."""
    parts = message.split(" ")
    kind = parts[0]
    if kind == "ERR":
        raise ProtocolError(
            f"Lua recusou o pedido {parts[1] if len(parts) > 1 else '?'}: {' '.join(parts[2:])}"
        )
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        raise ProtocolError(f"resposta sem id: {message[:80]!r}")
    rid = int(parts[1])
    if rid != expected_id:
        raise ProtocolError(f"resposta do pedido {rid}, esperava {expected_id}")
    if kind == "OK":
        rid, emu_frame, lagged, lag_count, shot = _ints(parts[1:], 5, "OK")
        return StepReply(rid, emu_frame, bool(lagged), lag_count, shot)
    if kind == "IN":
        rid, emu_frame, lagged, shot, mask, x, y = _ints(parts[1:], 7, "IN")
        return InputReply(rid, emu_frame, bool(lagged), shot, mask, x, y)
    if kind == "VAL":
        return " ".join(parts[2:])
    raise ProtocolError(f"tipo de resposta desconhecido: {kind}")
