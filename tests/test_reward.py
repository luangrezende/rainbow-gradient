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


def test_mid_track_start_counts_first_line_crossing_as_a_lap():
    o = RewardOracle(OracleConfig(laps_to_finish=5))
    o.reset(0.57, before_start=False)
    pos = 0.57
    for _ in range(25):
        pos = (pos + 0.02) % 1.0
        o.step(RaceSignals(pos))
    assert o.laps == 1


def test_game_saying_race_not_started_skips_first_crossing_even_near_line():
    o = RewardOracle()
    o.reset(0.2, before_start=True)
    pos = 0.2
    for _ in range(45):
        pos = (pos + 0.02) % 1.0
        o.step(RaceSignals(pos))
    assert o.laps == 0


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


def test_offroad_is_penalized_every_step_and_flagged():
    o = RewardOracle(OracleConfig(weights=RewardWeights(offroad=-0.2)))
    o.reset(0.2)
    on_sand = o.step(RaceSignals(0.21, offroad=True))
    on_road = o.step(RaceSignals(0.22))
    assert on_sand.reward.terms["offroad"] == -0.2 and "offroad" in on_sand.flags
    assert "offroad" not in on_road.reward.terms and "offroad" not in on_road.flags
    assert on_sand.reward.total < on_road.reward.total


def test_progress_made_on_sand_is_consumed_but_not_paid():
    o = RewardOracle(
        OracleConfig(weights=RewardWeights(offroad=-0.3, offroad_progress=0.0), checkpoints_per_lap=10)
    )
    o.reset(0.07)
    cut = o.step(RaceSignals(0.11, offroad=True))
    assert "progress" not in cut.reward.terms and "checkpoint" not in cut.reward.terms
    assert cut.reward.terms["offroad"] == -0.3 and "offroad_progress_withheld" in cut.flags
    back = o.step(RaceSignals(0.12))
    assert back.reward.terms["progress"] == pytest.approx(1.0), "só o avanço feito no asfalto é pago"


def test_shortcut_through_sand_pays_less_than_same_stretch_on_road():
    w = RewardWeights(offroad=-0.3, offroad_progress=0.0)

    def run(offroad_steps):
        o = RewardOracle(OracleConfig(weights=w))
        o.reset(0.1)
        total, pos = 0.0, 0.1
        for i in range(20):
            pos += 0.01
            total += o.step(RaceSignals(pos, offroad=i < offroad_steps)).reward.total
        return total

    assert run(offroad_steps=10) < run(offroad_steps=0)


def test_out_of_range_signal_is_rejected():
    with pytest.raises(ValueError):
        RewardOracle().step(RaceSignals(1.0))
