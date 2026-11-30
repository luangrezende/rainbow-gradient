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
    def __init__(self, cp, lap, surface=64):
        self.values = {0x10C0: cp, 0x10C1: lap, 0x10AE: surface}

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


def test_only_verified_sand_value_counts_as_offroad():
    src = RamProgressSource(MemoryMap.load(MEMORY_MAP, "47E103D8398CF5B7CBB42B95DF3A3C270691163B"))
    assert src.read(FakeRam(5, 128, surface=84)).offroad
    road = src.read(FakeRam(5, 128, surface=64))
    assert not road.offroad and road.surface == 64
    assert not src.read(FakeRam(5, 128, surface=70)).offroad


def test_smk_training_uses_stronger_offroad_penalty_and_override_keeps_other_weights():
    from rainbow_gradient.training.smk import OFFROAD_PENALTY, SmkRunConfig, with_offroad_penalty

    run = SmkRunConfig()
    assert run.oracle.weights.offroad == -OFFROAD_PENALTY == -0.30
    assert run.oracle.weights.offroad_progress == 0.0
    progress = run.oracle.weights.progress
    custom = with_offroad_penalty(SmkRunConfig(), 0.5)
    assert custom.oracle.weights.offroad == -0.5 and custom.oracle.weights.progress == progress
    with pytest.raises(ValueError):
        with_offroad_penalty(SmkRunConfig(), -1)


def test_game_lap_tells_if_race_has_started():
    src = RamProgressSource(MemoryMap.load(MEMORY_MAP, "47E103D8398CF5B7CBB42B95DF3A3C270691163B"))
    assert src.read(FakeRam(29, 127)).before_start is True
    assert src.read(FakeRam(17, 128)).before_start is False


def test_training_start_states_weight_go_and_add_curriculum_only_when_present(tmp_path):
    from rainbow_gradient.training.smk import START_STATE, SmkRunConfig, start_states

    (tmp_path / START_STATE).write_bytes(b"x")
    go = str(tmp_path / START_STATE)
    assert start_states(SmkRunConfig(), tmp_path) == [go]
    for cp in (15, 16):
        (tmp_path / f"smk-mc1-tt-cp{cp}.State").write_bytes(b"x")
    picks = start_states(SmkRunConfig(), tmp_path)
    assert picks.count(go) == 2 and len(picks) == 4
    assert start_states(SmkRunConfig(curriculum=False), tmp_path) == [go]


def test_smk_map_refuses_other_rom():
    from rainbow_gradient.games.ram_progress import UnverifiedMemoryMap

    with pytest.raises(UnverifiedMemoryMap):
        MemoryMap.load(MEMORY_MAP, "0" * 40)
