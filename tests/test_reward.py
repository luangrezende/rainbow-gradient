import pytest

from rainbow_gradient.learning.reward import OracleConfig, RaceSignals, RewardOracle, RewardWeights


def _drive(oracle, positions):
    return [oracle.step(RaceSignals(p)) for p in positions]


def test_forward_progress_is_rewarded_by_term():
    o = RewardOracle()
    o.reset(0.10)
    r = o.step(RaceSignals(0.12))
    assert r.reward.terms["progress"] == pytest.approx(100 * 0.02)
    assert r.reward.terms["time"] < 0


def test_finish_line_wrap_counts_as_forward():
    o = RewardOracle()
    o.reset(0.99)
    r = o.step(RaceSignals(0.01))
    assert r.reward.terms["progress"] == pytest.approx(2.0)
    assert "discontinuity" not in r.flags


def test_back_and_forth_does_not_farm_reward():
    o = RewardOracle()
    o.reset(0.50)
    steps = _drive(o, [0.52, 0.50, 0.52, 0.50, 0.52])
    progress = sum(s.reward.terms.get("progress", 0) for s in steps)
    assert progress == pytest.approx(2.0)
    assert sum(s.reward.terms.get("reverse", 0) for s in steps) < 0


def test_checkpoints_pay_once_in_order():
    o = RewardOracle(OracleConfig(checkpoints_per_lap=10))
    o.reset(0.08)
    steps = _drive(o, [0.11, 0.09, 0.11, 0.12])
    assert sum(s.reward.terms.get("checkpoint", 0) for s in steps) == 1.0


def test_three_laps_terminate_with_finish_bonus():
    o = RewardOracle(OracleConfig(laps_to_finish=3))
    o.reset(0.0)
    pos, last = 0.0, None
    for _ in range(3 * 50):
        pos = (pos + 0.02) % 1.0
        last = o.step(RaceSignals(pos))
        if last.terminated:
            break
    assert last is not None and last.terminated
    assert o.laps == 3 and last.reward.terms["finish"] == 50.0


def test_grid_behind_line_does_not_close_a_lap_on_first_crossing():
    o = RewardOracle(OracleConfig(laps_to_finish=3))
    o.reset(0.95)
    pos = 0.95
    for _ in range(5):
        pos = (pos + 0.02) % 1.0
        o.step(RaceSignals(pos))
    assert o.laps == 0
    for _ in range(50):
        pos = (pos + 0.02) % 1.0
        o.step(RaceSignals(pos))
    assert o.laps == 1


def test_teleport_is_flagged_and_not_paid():
    o = RewardOracle()
    o.reset(0.10)
    r = o.step(RaceSignals(0.40))
    assert "discontinuity" in r.flags and "progress" not in r.reward.terms


def test_stall_penalty_then_stuck_truncation():
    o = RewardOracle(OracleConfig(stall_steps=3, stuck_steps=5))
    o.reset(0.3)
    steps = _drive(o, [0.3] * 5)
    assert "stall" in steps[2].flags and steps[2].reward.terms["stall"] < 0
    assert steps[-1].stuck and not steps[-2].stuck


def test_circling_is_detected():
    o = RewardOracle(OracleConfig(circling_window=20, circling_ratio=4.0))
    o.reset(0.5)
    steps = _drive(o, [0.5 + (0.01 if i % 2 else 0.0) for i in range(30)])
    assert "circling" in steps[-1].flags


def test_fall_and_lap_mismatch_flags():
    o = RewardOracle(OracleConfig(weights=RewardWeights(fall=-7)))
    o.reset(0.2)
    r = o.step(RaceSignals(0.2, game_lap=2, fell=True))
    assert r.reward.terms["fall"] == -7 and {"fall", "lap_mismatch"} <= r.flags


def test_out_of_range_signal_is_rejected():
    with pytest.raises(ValueError):
        RewardOracle().step(RaceSignals(1.0))
