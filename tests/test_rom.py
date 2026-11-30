"""ROM sintética: só o cabeçalho no formato do N64, sem nenhum dado do jogo."""

import pytest

from rainbow_gradient.games.rom import inspect_rom, to_big_endian


def _synthetic_z64(name=b"MARIO KART 64", code=b"NKTE", size=0x2000):
    data = bytearray(size)
    data[0:4] = bytes.fromhex("80371240")
    data[0x20 : 0x20 + len(name)] = name
    data[0x3B:0x3F] = code
    data[0x3F] = 1
    for i in range(0x40, size):
        data[i] = i % 251
    return bytes(data)


def _swap16(b):
    out = bytearray(b)
    out[0::2], out[1::2] = b[1::2], b[0::2]
    return bytes(out)


def _swap32(b):
    out = bytearray(b)
    for i in range(0, len(b), 4):
        out[i : i + 4] = b[i : i + 4][::-1]
    return bytes(out)


@pytest.mark.parametrize("order,conv", [("z64", lambda b: b), ("v64", _swap16), ("n64", _swap32)])
def test_detects_byte_order_and_header(tmp_path, order, conv):
    z = _synthetic_z64()
    rom = tmp_path / f"x.{order}"
    rom.write_bytes(conv(z))
    info = inspect_rom(rom)
    assert info.byte_order == order
    assert info.is_mario_kart_64
    assert info.region == "USA"
    assert info.revision == 1
    assert to_big_endian(conv(z), order) == z


def test_same_game_different_dumps_share_normalized_hash(tmp_path):
    z = _synthetic_z64()
    (tmp_path / "a.z64").write_bytes(z)
    (tmp_path / "b.v64").write_bytes(_swap16(z))
    a, b = inspect_rom(tmp_path / "a.z64"), inspect_rom(tmp_path / "b.v64")
    assert a.sha1_z64 == b.sha1_z64 and a.sha1_file != b.sha1_file


def test_rejects_other_game_and_garbage(tmp_path):
    other = tmp_path / "o.z64"
    other.write_bytes(_synthetic_z64(name=b"OTHER GAME", code=b"NXXE"))
    assert not inspect_rom(other).is_mario_kart_64
    junk = tmp_path / "j.z64"
    junk.write_bytes(b"\x00" * 0x2000)
    with pytest.raises(ValueError):
        inspect_rom(junk)
