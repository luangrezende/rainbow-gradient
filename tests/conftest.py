import json
from pathlib import Path

import pytest

from snes_gym import game as g

PRESETS = Path(__file__).resolve().parents[1] / "configs" / "games"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SNES_GYM_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


def make_raw(**overrides):
    return {
        "id": "test",
        "name": "Teste",
        "actions": [{"name": "nada", "buttons": []}, {"name": "anda", "buttons": ["Right"]}],
        "signals": [{"name": "x", "address": "0x10", "kind": "u16le"}, {"name": "lives", "address": 32}],
        "progress": {"value": "x", "label": "pixels", "max_jump": 50},
        "rewards": [{"id": "progress", "kind": "progress", "weight": 1}],
        "start_states": ["a.State"],
        **overrides,
    }


def make_game(**overrides):
    return g.parse(make_raw(**overrides))


def preset(name):
    return json.loads((PRESETS / name).read_text(encoding="utf-8"))
