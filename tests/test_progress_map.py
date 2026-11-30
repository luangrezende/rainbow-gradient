import pytest

from rainbow_gradient.games.mk64.progress import MemoryMap, RamProgressSource, UnverifiedMemoryMap

VERIFIED = """
verified = true
rom_sha1 = "abc123"
provenance = "fixture de teste, não é endereço real"
lap_progress_scale = 1000.0
[fields.lap_progress]
domain = "RDRAM"
address = 100
kind = "f32"
[fields.lap]
domain = "RDRAM"
address = 200
kind = "u8"
"""


class Reader:
    def read_memory(self, domain, address, kind):
        return {100: 2250.0, 200: 2}[address]


def test_unverified_or_foreign_maps_are_refused(tmp_path):
    f = tmp_path / "m.toml"
    f.write_text(VERIFIED.replace("verified = true", "verified = false"), encoding="utf-8")
    with pytest.raises(UnverifiedMemoryMap, match="não verificado"):
        MemoryMap.load(f, "abc123")
    f.write_text(VERIFIED, encoding="utf-8")
    with pytest.raises(UnverifiedMemoryMap, match="outra ROM"):
        MemoryMap.load(f, "ffff")


def test_verified_map_reads_progress_fraction_and_lap(tmp_path):
    f = tmp_path / "m.toml"
    f.write_text(VERIFIED, encoding="utf-8")
    s = RamProgressSource(MemoryMap.load(f, "ABC123")).read(Reader())
    assert s.lap_progress == pytest.approx(0.25) and s.game_lap == 2
