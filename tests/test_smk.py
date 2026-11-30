import pytest

from rainbow_gradient.bridge import protocol as p
from rainbow_gradient.core.contracts import Rect
from rainbow_gradient.games.ram_progress import MemoryMap, RamProgressSource
from rainbow_gradient.games.smk.adapter import DRIVER_VIEW, TIME_TRIAL, SuperMarioKart
from rainbow_gradient.training.smk import MEMORY_MAP


def test_snes_layout_roundtrip_and_n64_only_button_rejected():
    layout = p.layout_for("SNES")
    mask = p.encode_buttons({"B": True, "Left": True}, layout)
    decoded = p.decode_buttons(mask, layout)
    assert decoded["B"] and decoded["Left"] and not decoded["Y"]
    with pytest.raises(p.ProtocolError):
        p.encode_buttons({"Z": True}, layout)


def test_smk_actions_use_real_snes_buttons_and_never_press_opposites():
    game = SuperMarioKart()
    assert game.action_count == 9
    for i in range(game.action_count):
        b = game.decode_action(i, 1).buttons
        assert set(b) <= set(p.SNES_BUTTONS)
        assert not (b["Left"] and b["Right"]) and not (b["B"] and b["Y"])
    assert SuperMarioKart(drift=True, items=True).action_count == 12


def test_smk_time_trial_viewport_is_driver_view_only():
    assert SuperMarioKart().viewport(TIME_TRIAL, 1) == DRIVER_VIEW
    assert not DRIVER_VIEW.intersects(Rect(0.0, 0.5, 1.0, 1.0))


class FakeRam:
    def __init__(self, cp, lap):
        self.values = {0x10C0: cp, 0x10C1: lap}

    def read_memory(self, domain, address, kind):
        assert domain == "WRAM"
        return self.values[address]


def test_verified_smk_map_turns_checkpoint_and_lap_into_signals():
    m = MemoryMap.load(MEMORY_MAP, "47E103D8398CF5B7CBB42B95DF3A3C270691163B")
    src = RamProgressSource(m)
    behind_line = src.read(FakeRam(29, 127))
    assert behind_line.lap_progress == pytest.approx(29 / 30) and behind_line.game_lap == 0
    second_lap = src.read(FakeRam(3, 129))
    assert second_lap.lap_progress == pytest.approx(0.1) and second_lap.game_lap == 1


def test_smk_map_refuses_other_rom():
    from rainbow_gradient.games.ram_progress import UnverifiedMemoryMap

    with pytest.raises(UnverifiedMemoryMap):
        MemoryMap.load(MEMORY_MAP, "0" * 40)
