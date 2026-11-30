import pytest

from rainbow_gradient.core.contracts import ControllerCommand, Rect
from rainbow_gradient.games.mk64.actions import ActionSetConfig, Throttle, build_action_set, nearest_action
from rainbow_gradient.games.mk64.adapter import TIME_TRIAL, VERSUS, MarioKart64, ViewportNotCalibrated


def test_default_action_set_is_steer_times_throttle():
    game = MarioKart64()
    assert game.action_count == 15
    labels = {a.label() for a in game.actions}
    assert len(labels) == 15


def test_drift_and_items_are_added_progressively():
    base = len(build_action_set(ActionSetConfig()))
    full = len(build_action_set(ActionSetConfig(drift=True, items=True)))
    assert full == base + 4 + 1


def test_decode_maps_to_real_n64_buttons_and_axis_range():
    game = MarioKart64()
    for i in range(game.action_count):
        cmd = game.decode_action(i, player=2)
        assert cmd.player == 2
        assert set(cmd.buttons) == {"A", "B", "R", "Z"}
        assert not (cmd.buttons["A"] and cmd.buttons["B"])
        assert -128 <= cmd.axes["X Axis"] <= 127
    with pytest.raises(IndexError):
        game.decode_action(game.action_count, 2)


def test_neutral_releases_everything():
    n = MarioKart64().neutral(2)
    assert not any(n.buttons.values()) and n.axes == {"X Axis": 0, "Y Axis": 0}


def test_nearest_action_labels_human_input():
    game = MarioKart64()
    human = ControllerCommand(1, {"A": True}, {"X Axis": -120})
    a = game.actions[nearest_action(game.actions, human, 127)]
    assert a.throttle is Throttle.ACCEL and a.steer == -1.0
    coast = game.actions[nearest_action(game.actions, ControllerCommand(1, {}, {"X Axis": 30}), 127)]
    assert coast.throttle is Throttle.COAST and coast.steer == 0.0


def test_versus_viewport_requires_calibration_and_no_overlap():
    assert MarioKart64().viewport(TIME_TRIAL, 1) == Rect(0, 0, 1, 1)
    with pytest.raises(ViewportNotCalibrated):
        MarioKart64().viewport(VERSUS, 2)
    with pytest.raises(ValueError, match="sobrepõem"):
        MarioKart64(versus_viewports={1: Rect(0, 0, 1, 0.6), 2: Rect(0, 0.5, 1, 1)})


def test_invalid_action_config_is_rejected():
    with pytest.raises(ValueError):
        ActionSetConfig(steer_levels=(0.0, 1.0))
    with pytest.raises(ValueError):
        ActionSetConfig(max_steer=200)
