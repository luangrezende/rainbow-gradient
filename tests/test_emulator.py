"""Integração real com EmuHawk + ROM local. Sem os dois, fica SKIP (relatado como BLOCKED, nunca PASS)."""

from pathlib import Path

import numpy as np
import pytest

from rainbow_gradient.bridge.launcher import EmuHawkInstance
from rainbow_gradient.core.contracts import ControllerCommand
from rainbow_gradient.games.rom import inspect_rom
from rainbow_gradient.settings import Settings, data_home

pytestmark = pytest.mark.emulator


def _configured() -> tuple[Path, Path]:
    s = Settings.load(data_home())
    if not (s.emuhawk_path and Path(s.emuhawk_path).is_file() and s.rom_path and Path(s.rom_path).is_file()):
        pytest.skip("BLOCKED: EmuHawk e ROM não configurados (rainbow-gradient config set)")
    return Path(s.emuhawk_path), Path(s.rom_path)


def _is_mk64(rom: Path) -> bool:
    try:
        return inspect_rom(rom).is_mario_kart_64
    except ValueError:
        return False


@pytest.fixture
def instance(tmp_path):
    emu, rom = _configured()
    inst = EmuHawkInstance(emu, rom, tmp_path, player=2)
    yield inst
    inst.stop()


def test_real_bridge_advances_frames_and_captures_core_video_with_any_rom(instance):
    link = instance.start()
    assert link.hello is not None and link.hello.system_id not in ("NULL", "none")
    neutral = ControllerCommand(2, {}, {"X Axis": 0, "Y Axis": 0})
    f1, r1 = link.step(neutral, repeat=1)
    f2, r2 = link.step(neutral, repeat=4)
    assert r2.emu_frame - r1.emu_frame == 4
    assert f2.pixels.ndim == 3 and f2.pixels.shape[2] == 3
    for _ in range(300):
        f2, _ = link.step(neutral, repeat=1)
    assert np.asarray(f2.pixels).std() > 0, "300 frames depois o jogo deveria ter imagem"


SMK_GO = data_home() / "states" / "smk-mc1-tt-go.State"


def _smk_link(inst):
    if not SMK_GO.is_file():
        pytest.skip("BLOCKED: falta o savestate do SMK (rainbow-gradient smk prepare)")
    link = inst.start()
    if link.hello is None or link.hello.system_id != "SNES":
        pytest.skip("BLOCKED: a ROM configurada não é o Super Mario Kart")
    link.load_state(str(SMK_GO))
    return link


def test_real_smk_commands_on_p2_never_move_p1_kart(instance):
    link = _smk_link(instance)
    push = ControllerCommand(2, {"B": True, "Left": True, "R": True}, {})
    for _ in range(60):
        link.step(push, repeat=2)
    assert link.read_memory("WRAM", 0x10EA, "u16le") == 0
    assert link.read_memory("WRAM", 0x10C0, "u8") == 29


def test_real_smk_checkpoint_and_lap_behave_as_mapped(tmp_path):
    emu, rom = _configured()
    inst = EmuHawkInstance(emu, rom, tmp_path / "p1", player=1)
    try:
        link = _smk_link(inst)
        assert link.read_memory("WRAM", 0x10C0, "u8") == 29
        assert link.read_memory("WRAM", 0x10C1, "u8") == 127
        seen = []
        for _ in range(120):
            link.step(ControllerCommand(1, {"B": True}, {}), repeat=2)
            cp = int(link.read_memory("WRAM", 0x10C0, "u8"))
            if not seen or seen[-1] != cp:
                seen.append(cp)
        assert link.read_memory("WRAM", 0x10C1, "u8") == 128
        assert seen[:4] == [29, 0, 1, 2]
    finally:
        inst.stop()


def test_real_smk_surface_reads_road_then_sand(tmp_path):
    emu, rom = _configured()
    inst = EmuHawkInstance(emu, rom, tmp_path / "sand", player=1)
    try:
        link = _smk_link(inst)
        seen = []
        for buttons, n in (({"B": True}, 40), ({"B": True, "Left": True}, 25), ({"B": True}, 30)):
            for _ in range(n):
                link.step(ControllerCommand(1, buttons, {}), repeat=2)
                seen.append(int(link.read_memory("WRAM", 0x10AE, "u8")))
        assert seen[0] == 64, "largada é asfalto"
        assert 84 in seen[40:], "virando para a esquerda o kart entra na areia"
    finally:
        inst.stop()


def test_real_mk64_handshake(instance):
    if not _is_mk64(instance.rom):
        pytest.skip("BLOCKED: a ROM configurada não é Mario Kart 64")
    link = instance.start()
    assert link.hello is not None and link.hello.system_id == "N64"
