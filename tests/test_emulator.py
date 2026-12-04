"""Integração real com EmuHawk e ROM do dono, no perfil real de dados. Sem eles fica SKIP (BLOCKED, nunca PASS)."""

import os
from pathlib import Path

import numpy as np
import pytest

from snes_gym import game as g
from snes_gym.bridge.launcher import EmuHawkInstance

pytestmark = pytest.mark.emulator


@pytest.fixture
def real_game(monkeypatch):
    home = Path(os.environ.get("LOCALAPPDATA", "")) / "SnesGym"
    monkeypatch.setenv("SNES_GYM_HOME", str(home))
    from snes_gym.paths import Settings

    emu = Settings.load().emuhawk()
    games = [p for p in g.list_games(home / "games") if not g.load(p).check()]
    if emu is None or not games:
        pytest.skip("BLOCKED: EmuHawk ou jogo pronto ausentes no perfil real")
    return emu, g.load(games[0])


def test_real_bridge_steps_reads_ram_and_loads_the_start_state(real_game, tmp_path):
    emu, game = real_game
    inst = EmuHawkInstance(emu, Path(game.rom), tmp_path, player=1)
    link = inst.start()
    try:
        assert link.hello is not None and link.hello.system_id == "SNES"
        assert link.hello.rom_hash.lower() == game.rom_sha1
        first = link.load_state(str(game.state_path(game.start_states[0])))
        after = link.step({}, repeat=4)
        assert after.emu_frame - first.emu_frame == 4
        assert np.asarray(after.pixels).std() > 0
        fields = [(s.domain, s.address, s.kind) for s in game.signals if s.address is not None]
        assert len(link.read_memory(fields)) == len(fields)
    finally:
        inst.stop()
