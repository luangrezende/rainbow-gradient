"""Identifica uma ROM de N64 pelo cabeçalho e pelo hash, lendo o arquivo no lugar (sem copiar)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

# Os 4 primeiros bytes revelam a ordem de bytes do dump.
_BYTE_ORDERS = {
    bytes.fromhex("80371240"): "z64",
    bytes.fromhex("37804012"): "v64",
    bytes.fromhex("40123780"): "n64",
}
_REGIONS = {"E": "USA", "P": "Europe", "J": "Japan", "U": "Australia", "D": "Germany", "F": "France"}


@dataclass(frozen=True, slots=True)
class RomInfo:
    path: str
    size: int
    byte_order: str
    internal_name: str
    game_code: str
    region: str
    revision: int
    sha1_file: str
    sha1_z64: str

    @property
    def is_mario_kart_64(self) -> bool:
        return self.game_code[1:3] == "KT" and self.internal_name.upper().replace(" ", "") == "MARIOKART64"


def to_big_endian(data: bytes, byte_order: str) -> bytes:
    if byte_order == "z64":
        return data
    arr = bytearray(data)
    if byte_order == "v64":
        arr[0::2], arr[1::2] = data[1::2], data[0::2]
    elif byte_order == "n64":
        for i in range(0, len(arr) - len(arr) % 4, 4):
            arr[i : i + 4] = data[i : i + 4][::-1]
    else:
        raise ValueError(byte_order)
    return bytes(arr)


def inspect_rom(path: Path) -> RomInfo:
    size = path.stat().st_size
    if size < 0x1000 or size > 128 * 1024 * 1024:
        raise ValueError(f"tamanho incompatível com ROM de N64: {size} bytes")
    file_hash, z64_hash = hashlib.sha1(), hashlib.sha1()
    header = b""
    byte_order = ""
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            if not byte_order:
                byte_order = _BYTE_ORDERS.get(chunk[:4], "")
                if not byte_order:
                    raise ValueError("assinatura de ROM de N64 não reconhecida")
                header = to_big_endian(chunk[:0x40], byte_order)
            file_hash.update(chunk)
            z64_hash.update(to_big_endian(chunk, byte_order))
    name = header[0x20:0x34].decode("ascii", errors="replace").strip("\x00 ").strip()
    code = header[0x3B:0x3F].decode("ascii", errors="replace")
    return RomInfo(
        path=str(path),
        size=size,
        byte_order=byte_order,
        internal_name=name,
        game_code=code,
        region=_REGIONS.get(code[3:4], f"desconhecida ({code[3:4]!r})"),
        revision=header[0x3F],
        sha1_file=file_hash.hexdigest(),
        sha1_z64=z64_hash.hexdigest(),
    )
