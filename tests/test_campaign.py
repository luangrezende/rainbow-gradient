"""Campanha de fases com emulador falso (infraestrutura; não prova nada sobre um jogo real)."""

import json
import random
import threading
from dataclasses import replace

import pytest

from snes_gym import archive, campaign
from snes_gym import game as g
from snes_gym.env import GameEnv
from snes_gym.reward import RewardEngine
from snes_gym.training.rival import Metrics, is_better

from .conftest import make_game, make_raw
from .test_env import FakeLink

CAMPAIGN = {
    "levels": [
        {"name": "Fase 1", "states": ["f1.State", "f1-meio.State"]},
        {"name": "Fase 2", "states": ["f2.State"]},
        {"name": "Fase 3", "states": ["f3.State"]},
    ],
    "between": [{"buttons": [], "steps": 3}, {"buttons": ["B"], "steps": 2}],
}


def _game(tmp_path, states, levels_passed=None, **overrides):
    raw = make_raw(
        **{
            "perception": {"width": 32, "height": 28, "stack": 2},
            "start_states": ["f1.State"],
            "campaign": CAMPAIGN,
            "end": [{"when": "progress >= 20", "outcome": "finished"}],
            **overrides,
        }
    )
    path = tmp_path / "games" / "test" / "game.json"
    (path.parent / "states").mkdir(parents=True)
    g.write_json_atomic(path, raw)
    for name in states:
        (path.parent / "states" / name).write_bytes(b"estado")
    if levels_passed is not None:
        (path.parent / "rival").mkdir()
        (path.parent / "rival" / "champion.json").write_text(
            json.dumps({"version": 1, "metrics": {"levels": levels_passed}}), encoding="utf-8"
        )
    return g.load(path)


def test_campaign_keeps_the_levels_in_order_with_their_starts():
    game = make_game(campaign=CAMPAIGN)
    assert [lv.name for lv in game.campaign.levels] == ["Fase 1", "Fase 2", "Fase 3"]
    assert game.campaign.level_of("f1-meio.State") == 0 and game.campaign.level_of("f3.State") == 2
    assert game.campaign.between[1] == g.Press(("B",), 2)


@pytest.mark.parametrize(
    "broken",
    [
        {"levels": [{"name": "vazia", "states": []}]},
        {"levels": [{"states": ["a.State"]}, {"states": ["a.State"]}]},
        {"levels": [{"states": ["a.State"]}], "between": [{"buttons": ["Turbo"], "steps": 1}]},
    ],
)
def test_broken_campaign_is_refused(broken):
    with pytest.raises(g.GameError):
        make_game(campaign=broken)


def test_rule_can_compare_a_signal_with_its_value_at_the_start():
    game = make_game(end=[{"when": "lives < lives_start", "outcome": "failed"}])
    engine = RewardEngine(game)
    engine.reset({"x": 0, "lives": 6})
    assert engine.step({"x": 5, "lives": 6}).outcome is None
    assert engine.step({"x": 6, "lives": 5}).outcome == "failed"


def test_training_starts_on_the_first_level_until_the_rival_passes_it(tmp_path):
    game = _game(tmp_path, ["f1.State", "f1-meio.State", "f2.State"], levels_passed=0)
    assert sorted(campaign.training_pool(game)) == ["f1-meio.State", "f1.State"]


def test_training_moves_to_the_next_level_and_keeps_a_quarter_on_the_earlier_ones(tmp_path):
    game = _game(tmp_path, ["f1.State", "f1-meio.State", "f2.State"], levels_passed=1)
    pool = campaign.training_pool(game)
    earlier = pool.count("f1.State") + pool.count("f1-meio.State")
    assert pool.count("f2.State") == 3 * earlier and pool.count("f1.State") == pool.count("f1-meio.State")


def test_review_share_sets_the_fraction_of_attempts_on_the_earlier_levels(tmp_path):
    names = ["f1.State", "f1-meio.State", "f2.State"]
    game = _game(tmp_path, names, levels_passed=1, campaign={**CAMPAIGN, "review_share": 0.1})
    pool = campaign.training_pool(game)
    earlier = pool.count("f1.State") + pool.count("f1-meio.State")
    assert pool.count("f2.State") == 9 * earlier


def test_review_share_zero_keeps_training_only_from_the_frontier_on(tmp_path):
    names = ["f1.State", "f1-meio.State", "f2.State"]
    game = _game(tmp_path, names, levels_passed=1, campaign={**CAMPAIGN, "review_share": 0})
    assert campaign.training_pool(game) == ["f2.State"]


def test_review_share_must_stay_below_one(tmp_path):
    with pytest.raises(g.GameError, match="review_share"):
        _game(tmp_path, ["f1.State"], campaign={**CAMPAIGN, "review_share": 1})


def test_start_share_makes_that_fraction_of_attempts_begin_at_the_start_of_the_level(tmp_path):
    names = ["f1.State", "f1-meio.State", "f1-auto400.State", "f1-auto800.State", "f2.State"]
    game = _game(tmp_path, names, levels_passed=0, campaign={**CAMPAIGN, "start_share": 0.5})
    known = {"f1-auto400.State": {"level": 0, "at": 400}, "f1-auto800.State": {"level": 0, "at": 800}}
    g.write_json_atomic(game.states_dir / campaign.REGISTRY, known)
    pool = campaign.training_pool(game)
    assert pool.count("f1.State") == 3 and len(pool) == 6


def test_ahead_share_trains_the_levels_already_reached_beyond_the_frontier(tmp_path):
    names = ["f1.State", "f1-meio.State", "f2.State"]
    game = _game(tmp_path, names, levels_passed=0, campaign={**CAMPAIGN, "ahead_share": 0.25})
    pool = campaign.training_pool(game)
    assert pool.count("f2.State") * 3 == pool.count("f1.State") + pool.count("f1-meio.State")
    assert "f3.State" not in pool


def test_without_ahead_share_the_levels_beyond_the_frontier_stay_out(tmp_path):
    game = _game(tmp_path, ["f1.State", "f2.State"], levels_passed=0)
    assert campaign.training_pool(game) == ["f1.State"]


def test_advance_on_reached_trains_the_furthest_level_anyone_got_to(tmp_path):
    game = _game(
        tmp_path, ["f1.State", "f2.State"], levels_passed=0, campaign={**CAMPAIGN, "advance": "reached"}
    )
    assert campaign.frontier(game) == 1
    pool = campaign.training_pool(game)
    assert pool.count("f2.State") == 3 * pool.count("f1.State")


def test_live_that_loses_jumps_to_the_level_the_training_already_reached(tmp_path):
    game = _game(
        tmp_path, ["f1.State", "f2.State"], levels_passed=0, campaign={**CAMPAIGN, "advance": "reached"}
    )
    assert campaign.level_after_loss(game, 0) == 1


def test_live_that_loses_never_goes_back(tmp_path):
    game = _game(tmp_path, ["f1.State", "f2.State", "f3.State"], levels_passed=0)
    assert campaign.level_after_loss(game, 2) == 2


def test_unknown_advance_is_refused(tmp_path):
    with pytest.raises(g.GameError, match="advance"):
        _game(tmp_path, ["f1.State"], campaign={**CAMPAIGN, "advance": "sempre"})


def test_start_share_must_stay_below_one(tmp_path):
    with pytest.raises(g.GameError, match="start_share"):
        _game(tmp_path, ["f1.State"], campaign={**CAMPAIGN, "start_share": 1})


def test_training_stays_on_the_passed_level_while_the_next_one_has_no_start_yet(tmp_path):
    game = _game(tmp_path, ["f1.State"], levels_passed=1)
    assert campaign.frontier(game) == 0 and campaign.training_pool(game) == ["f1.State"]


class SavingLink(FakeLink):
    def save_state(self, path):
        with open(path, "wb") as fh:
            fh.write(b"estado gravado")


def test_finishing_a_level_records_the_start_of_the_next_one_through_the_game(tmp_path):
    game = _game(tmp_path, ["f1.State"])
    link = SavingLink()
    env = GameEnv(link, game, max_steps=50)
    env.on_finish = campaign.record_next_level
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    done, info = False, {}
    while not done:
        _, _, terminated, truncated, info = env.step(1)
        done = terminated or truncated
    assert info["outcome"] == "finished"
    assert game.state_path("f2.State").read_bytes() == b"estado gravado"
    assert link.pressed[-2:] == [["B"], ["B"]]
    assert not game.state_path("f3.State").exists()


class CabinLink(SavingLink):
    """Depois de terminar a fase, o mapa leva a uma tela parada (cabana, loja): Right não anda mais."""

    def __init__(self):
        super().__init__()
        self.in_cabin = False

    def step(self, buttons, repeat=1):
        if buttons.get("B"):
            self.in_cabin = True
        if self.in_cabin:
            buttons = {**buttons, "Right": False}
        return super().step(buttons, repeat)


def _finish_level_one(tmp_path, link):
    camp = {**CAMPAIGN, "enter_check": [{"buttons": ["Right"], "steps": 4}]}
    game = _game(tmp_path, ["f1.State"], campaign=camp)
    events = []
    env = GameEnv(link, game, max_steps=50)
    env.on_finish = lambda e: campaign.record_next_level(e, events.append)
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    _run(env)
    return game, events


def test_next_level_start_that_does_not_move_is_discarded_and_logged(tmp_path):
    game, events = _finish_level_one(tmp_path, CabinLink())
    assert not game.state_path("f2.State").exists()
    assert not list(game.states_dir.glob("*gravando*"))
    assert events == [
        {"event": "next_level", "result": "rejected", "from": "f1.State", "level": 1, "moved": 0.0}
    ]


class SameLevelLink(SavingLink):
    """O caminho do mapa volta para a fase que acabou: entra no mesmo ponto de largada dela."""

    def step(self, buttons, repeat=1):
        if buttons.get("B"):
            self.x = 0
        return super().step(buttons, repeat)


def test_next_level_entry_that_lands_on_the_start_of_the_level_just_finished_is_discarded(tmp_path):
    game, events = _finish_level_one(tmp_path, SameLevelLink())
    assert not game.state_path("f2.State").exists()
    assert not list(game.states_dir.glob("*gravando*"))
    assert events == [{"event": "next_level", "result": "same_level", "from": "f1.State", "level": 1}]


def test_next_level_start_that_moves_is_kept(tmp_path):
    game, events = _finish_level_one(tmp_path, SavingLink())
    assert game.state_path("f2.State").read_bytes() == b"estado gravado"
    assert events[-1]["state"] == "f2.State" and events[-1]["moved"] > 0


def test_rival_that_passes_more_levels_wins_even_if_the_other_went_further_on_its_level():
    ahead = Metrics(False, 100.0, 300, 0, levels=2)
    behind = Metrics(True, 5000.0, 400, 0, levels=1)
    assert is_better(ahead, behind) and not is_better(behind, ahead)
    assert is_better(Metrics(False, 900.0, 300, 0, levels=1), Metrics(False, 800.0, 300, 0, levels=1))


def _run(env, action=1):
    done, info = False, {}
    while not done:
        _, _, terminated, truncated, info = env.step(action)
        done = terminated or truncated
    return info


def _recording_env(tmp_path, every, end):
    camp = {**CAMPAIGN, "checkpoint_every": every}
    game = _game(tmp_path, ["f1.State"], levels_passed=0, campaign=camp, end=end)
    env = GameEnv(SavingLink(), game, max_steps=200)
    env.on_step = campaign.CheckpointRecorder(game)
    env.start_pool = ["f1.State"]
    return game, env


def test_progress_on_the_unpassed_level_records_starts_along_the_way(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "progress >= 1000", "outcome": "finished"}])
    env.reset(seed=0)
    _run(env)
    known = campaign.checkpoints(game)
    assert {n: cp["at"] for n, cp in known.items()} == {
        "f1-auto200.State": 200,
        "f1-auto400.State": 400,
        "f1-auto600.State": 600,
        "f1-auto800.State": 800,
    }
    assert all(cp["level"] == 0 for cp in known.values())
    assert game.state_path("f1-auto200.State").read_bytes() == b"estado gravado"
    assert {"f1-auto200.State", "f1-auto800.State"} <= set(campaign.training_pool(game))
    assert not list(game.states_dir.glob("*-gravando*"))


def test_start_where_the_ai_dies_right_after_is_thrown_away(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "progress >= 300", "outcome": "failed"}])
    env.reset(seed=0)
    _run(env)
    assert campaign.checkpoints(game) == {}
    assert not list(game.states_dir.glob("*auto*"))


def test_a_start_recorded_on_the_way_continues_counting_from_where_it_was(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "progress >= 300", "outcome": "finished"}])
    env.reset(seed=0)
    _run(env)
    assert list(campaign.checkpoints(game)) == ["f1-auto200.State"]
    env.start_pool = ["f1-auto200.State"]
    env.reset(seed=0)
    _run(env)
    assert campaign.level_index(game, "f1-auto200.State") == 0
    assert campaign.checkpoints(game)["f1-auto400.State"] == {"level": 0, "at": 400}


def test_passed_level_records_no_starts(tmp_path):
    camp = {**CAMPAIGN, "checkpoint_every": 40}
    game = _game(tmp_path, ["f1.State"], levels_passed=1, campaign=camp, end=[])
    env = GameEnv(SavingLink(), game, max_steps=200)
    env.on_step = campaign.CheckpointRecorder(game)
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    _run(env)
    assert campaign.checkpoints(game) == {}


def test_every_start_recorded_or_thrown_away_goes_to_the_log(tmp_path):
    events = []
    camp = {**CAMPAIGN, "checkpoint_every": 200}
    game = _game(
        tmp_path,
        ["f1.State"],
        levels_passed=0,
        campaign=camp,
        end=[{"when": "progress >= 300", "outcome": "failed"}],
    )
    env = GameEnv(SavingLink(), game, max_steps=200)
    env.on_step = campaign.CheckpointRecorder(game, events.append)
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    _run(env)
    assert events == [
        {
            "event": "checkpoint",
            "result": "died",
            "level": 0,
            "at": 200.0,
            "from": "f1.State",
            "survived_steps": 13,
        }
    ]


def test_recording_the_next_level_goes_to_the_log(tmp_path):
    events = []
    game = _game(tmp_path, ["f1.State"])
    env = GameEnv(SavingLink(), game, max_steps=50)
    env.on_finish = lambda e: campaign.record_next_level(e, events.append)
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    _run(env)
    assert events == [{"event": "next_level", "from": "f1.State", "level": 1, "state": "f2.State"}]


def test_a_stretch_whose_start_was_removed_gets_a_new_one(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "progress >= 1000", "outcome": "finished"}])
    g.write_json_atomic(game.states_dir / campaign.REGISTRY, {"f1-auto800.State": {"level": 0, "at": 800}})
    env.reset(seed=0)
    _run(env)
    assert sorted(cp["at"] for cp in campaign.checkpoints(game).values()) == [200, 400, 600, 800]


def test_start_saved_while_the_kong_was_already_dying_is_thrown_away(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "steps >= 60", "outcome": "failed"}])
    env.reset(seed=0)
    for _ in range(25):
        env.step(1)
    done = False
    while not done:
        _, _, terminated, truncated, _ = env.step(0)
        done = terminated or truncated
    assert campaign.checkpoints(game) == {}


def test_level_with_its_own_way_in_uses_it_instead_of_the_common_one(tmp_path):
    camp = {
        **CAMPAIGN,
        "levels": [
            {"name": "Fase 1", "states": ["f1.State"]},
            {
                "name": "Fase 2",
                "states": ["f2.State"],
                "enter": [{"buttons": ["Down"], "steps": 2}, {"buttons": ["A"], "steps": 1}],
            },
        ],
    }
    game = _game(tmp_path, ["f1.State"], campaign=camp)
    link = SavingLink()
    env = GameEnv(link, game, max_steps=50)
    env.on_finish = campaign.record_next_level
    env.start_pool = ["f1.State"]
    env.reset(seed=0)
    _run(env)
    assert game.campaign.levels[1].enter == (g.Press(("Down",), 2), g.Press(("A",), 1))
    assert link.pressed[-3:] == [["Down"], ["Down"], ["A"]]
    assert game.state_path("f2.State").exists()


class ShaftLink(SavingLink):
    """Anda até x 100 (a parede) e daí sobe: y cai 2 por frame segurando Right."""

    def load_state(self, path):
        self.y = 1000
        return super().load_state(path)

    def step(self, buttons, repeat=1):
        frame = super().step(buttons, repeat)
        if self.x > 100:
            self.y -= self.x - 100
            self.x = 100
        return frame

    def read_memory(self, fields):
        return [float(self.x), 3.0, float(self.y)][: len(fields)]


SHAFT_SIGNALS = [
    {"name": "x", "address": "0x10", "kind": "u16le"},
    {"name": "lives", "address": 32},
    {"name": "y", "address": "0x20", "kind": "u16le"},
]


def _shaft_env(tmp_path, climb=True, registry=None):
    camp = {**CAMPAIGN, "checkpoint_every": 200}
    if climb:
        camp |= {"checkpoint_climb": "climb", "checkpoint_climb_every": 200}
    game = _game(
        tmp_path,
        ["f1.State"],
        levels_passed=0,
        campaign=camp,
        signals=SHAFT_SIGNALS,
        rewards=[
            {"id": "progress", "kind": "progress", "weight": 1},
            {"id": "climb", "kind": "record", "value": "-y", "weight": 0.1},
        ],
        end=[{"when": "y <= 500", "outcome": "finished"}],
    )
    if registry:
        g.write_json_atomic(game.states_dir / campaign.REGISTRY, registry)
    env = GameEnv(ShaftLink(), game, max_steps=400)
    env.on_step = campaign.CheckpointRecorder(game)
    env.start_pool = ["f1.State"]
    return game, env


def test_climbing_a_shaft_where_x_stops_records_starts_on_the_way_up(tmp_path):
    game, env = _shaft_env(tmp_path)
    env.reset(seed=0)
    _run(env)
    known = campaign.checkpoints(game)
    assert sorted(int(cp["up"]) // 200 for cp in known.values()) == [1, 2]
    assert all(cp["at"] == 100 and cp["level"] == 0 for cp in known.values())
    assert all(game.state_path(name).is_file() and "-up" in name for name in known)
    assert set(known) <= set(campaign.training_pool(game))


def test_without_checkpoint_climb_a_shaft_records_nothing(tmp_path):
    game, env = _shaft_env(tmp_path, climb=False)
    env.reset(seed=0)
    _run(env)
    assert campaign.checkpoints(game) == {}


def test_climb_stretches_that_already_have_a_start_are_not_recorded_again(tmp_path):
    taken = {
        "f1-auto100.State": {"level": 0, "at": 100},
        "f1-auto100-up210.State": {"level": 0, "at": 100, "up": 210},
    }
    game, env = _shaft_env(tmp_path, registry=taken)
    env.reset(seed=0)
    _run(env)
    new = {n: cp for n, cp in campaign.checkpoints(game).items() if n not in taken}
    assert sorted(int(cp["up"]) // 200 for cp in new.values()) == [2]


def test_checkpoint_climb_must_name_a_record_reward():
    with pytest.raises(g.GameError, match="checkpoint_climb"):
        make_game(campaign={**CAMPAIGN, "checkpoint_every": 200, "checkpoint_climb": "progress"})


def _focused_game(tmp_path, share, count=1, **extra):
    camp = {**CAMPAIGN, "checkpoint_every": 200, "focus_share": share, "focus_count": count, **extra}
    names = ["f1.State", "f1-auto200.State", "f1-auto400.State", "f1-auto600.State", "f1-auto600-up300.State"]
    game = _game(tmp_path, names, levels_passed=0, campaign=camp)
    g.write_json_atomic(
        game.states_dir / campaign.REGISTRY,
        {
            "f1-auto200.State": {"level": 0, "at": 200},
            "f1-auto400.State": {"level": 0, "at": 400},
            "f1-auto600.State": {"level": 0, "at": 600},
            "f1-auto600-up300.State": {"level": 0, "at": 600, "up": 300},
        },
    )
    return game


def test_focus_gives_the_furthest_starts_of_the_level_in_training_their_share(tmp_path):
    pool = campaign.training_pool(_focused_game(tmp_path, 0.5), passed=0)
    level_one = [s for s in pool if s.startswith("f1")]
    assert level_one.count("f1-auto600-up300.State") / len(level_one) >= 0.5


def test_focus_counts_climb_as_further_than_the_same_x(tmp_path):
    pool = campaign.training_pool(_focused_game(tmp_path, 0.5, count=2), passed=0)
    level_one = [s for s in pool if s.startswith("f1")]
    top = level_one.count("f1-auto600-up300.State") + level_one.count("f1-auto600.State")
    assert top / len(level_one) >= 0.5
    assert level_one.count("f1-auto600-up300.State") == level_one.count("f1-auto600.State")


def test_without_focus_the_pool_is_unchanged(tmp_path):
    focused = campaign.training_pool(_focused_game(tmp_path, 0.0), passed=0)
    assert focused.count("f1-auto600-up300.State") == focused.count("f1-auto200.State")


@pytest.mark.parametrize("broken", [{"focus_share": 1}, {"focus_share": -0.1}, {"focus_count": 0}])
def test_focus_is_validated(broken):
    with pytest.raises(g.GameError, match="focus"):
        make_game(campaign={**CAMPAIGN, "focus_share": 0.3, **broken})


def test_death_on_the_level_in_training_is_remembered_where_it_happened(tmp_path):
    game, env = _recording_env(tmp_path, 200, [{"when": "progress >= 300", "outcome": "failed"}])
    env.reset(seed=0)
    _run(env)
    [death] = campaign.deaths(game)
    assert death["level"] == 0 and 300 <= death["at"] < 320 and death["up"] == 0


def _deaths_game(tmp_path, spots, **camp):
    game = _focused_game(tmp_path, 0.0, **camp)
    deaths = [{"level": 0, "at": at, "up": 0.0} for at, count in spots for _ in range(count)]
    g.write_json_atomic(game.states_dir / campaign.DEATHS, {"deaths": deaths})
    return game


def test_where_deaths_pile_up_a_share_of_attempts_starts_right_before_that_spot(tmp_path):
    pool = campaign.training_pool(_deaths_game(tmp_path, [(520, 40), (250, 10)], death_share=0.5), passed=0)
    level_one = [s for s in pool if s.startswith("f1")]
    before = level_one.count("f1-auto400.State") + level_one.count("f1-auto200.State")
    assert before / len(level_one) >= 0.5
    assert level_one.count("f1-auto400.State") > level_one.count("f1-auto600.State")


def test_death_gap_keeps_the_practice_starts_that_far_behind_the_death_spot(tmp_path):
    near = campaign.role_pool(_deaths_game(tmp_path / "near", [(520, 40)]), "hotspot", passed=0)
    far = campaign.role_pool(_deaths_game(tmp_path / "far", [(520, 40)], death_gap=200), "hotspot", passed=0)
    assert near == ("hotspot", ["f1-auto400.State", "f1-auto200.State"])
    assert far == ("hotspot", ["f1-auto200.State", "f1.State"])


def test_negative_death_gap_is_refused():
    with pytest.raises(g.GameError, match="death_gap"):
        make_game(campaign={**CAMPAIGN, "death_gap": -1})


def test_deaths_spread_over_the_level_change_nothing(tmp_path):
    spread = campaign.training_pool(
        _deaths_game(tmp_path, [(50, 12), (250, 12), (450, 12), (650, 12)]), passed=0
    )
    assert spread.count("f1-auto400.State") == spread.count("f1-auto600.State")


def test_practice_before_the_death_spot_is_on_by_default():
    assert make_game(campaign=CAMPAIGN).campaign.death_share == 0.2


@pytest.mark.parametrize("share", [1, -0.1])
def test_death_share_is_validated(share):
    with pytest.raises(g.GameError, match="death_share"):
        make_game(campaign={**CAMPAIGN, "death_share": share})


def test_emulator_with_the_start_role_only_starts_at_the_beginning_of_the_level(tmp_path):
    assert campaign.role_pool(_focused_game(tmp_path, 0.0), "start", passed=0) == ("start", ["f1.State"])


def test_emulator_with_the_hotspot_role_starts_right_before_where_deaths_pile_up(tmp_path):
    role, pool = campaign.role_pool(_deaths_game(tmp_path, [(520, 40)]), "hotspot", passed=0)
    assert role == "hotspot" and pool == ["f1-auto400.State", "f1-auto200.State"]


def test_role_without_starts_falls_back_to_the_mixed_draw_and_says_so(tmp_path):
    game = _focused_game(tmp_path, 0.0)
    assert campaign.role_pool(game, "hotspot", passed=0) == ("mix", campaign.training_pool(game, passed=0))


def test_unknown_role_is_refused():
    with pytest.raises(g.GameError, match="roles"):
        make_game(campaign={**CAMPAIGN, "roles": ["start", "voar"]})


def test_progress_reported_with_checkpoint_climb_adds_the_height_climbed(tmp_path):
    game, env = _shaft_env(tmp_path)
    env.reset(seed=0)
    info = _run(env)
    assert info["up"] == pytest.approx(500, abs=10)
    assert info["progress"] == pytest.approx(100 + info["up"])
    assert all(cp["at"] == 100 for cp in campaign.checkpoints(game).values())


def test_progress_without_checkpoint_climb_is_only_the_odometer(tmp_path):
    game, env = _shaft_env(tmp_path, climb=False)
    env.reset(seed=0)
    info = _run(env)
    assert info["progress"] == 100 and info["up"] == 0


def test_length_from_a_start_on_the_way_counts_its_climb(tmp_path, monkeypatch):
    game = _focused_game(tmp_path, 0.0)
    monkeypatch.setenv("SNES_GYM_HOME", str(tmp_path))
    run = campaign.runs_dir() / "test-a"
    run.mkdir(parents=True)
    row = {"start": "f1-auto600-up300", "outcome": "finished", "progress": 100.0}
    (run / "episodes.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert campaign.phase_lengths(game)[1] == 1000.0


class PartnerLink(SavingLink):
    """O parceiro entra quando o Kong passa de x 60: o achado raro de um emulador."""

    def read_memory(self, fields):
        return [float(self.x), 3.0, 1.0 if self.x >= 60 else 0.0][: len(fields)]


PARTNER_SIGNALS = [
    {"name": "x", "address": "0x10", "kind": "u16le"},
    {"name": "lives", "address": 32},
    {"name": "partner", "address": 48},
]


def _event_env(tmp_path, **camp):
    game = _game(
        tmp_path,
        ["f1.State"],
        levels_passed=0,
        campaign={**CAMPAIGN, "checkpoint_every": 1000, "event_terms": ["kong_in"], "event_lead": 4, **camp},
        signals=PARTNER_SIGNALS,
        rewards=[
            {"id": "progress", "kind": "progress", "weight": 1},
            {"id": "kong_in", "kind": "delta", "value": "partner", "clip": "gain", "weight": 25},
        ],
        end=[{"when": "progress >= 200", "outcome": "finished"}],
    )
    env = GameEnv(PartnerLink(), game, max_steps=400)
    env.on_step = campaign.CheckpointRecorder(game)
    env.start_pool = ["f1.State"]
    return game, env


def test_a_rare_reward_records_a_start_from_a_little_before_it(tmp_path):
    game, env = _event_env(tmp_path)
    env.reset(seed=0)
    _run(env)
    found = {n: cp for n, cp in campaign.checkpoints(game).items() if cp.get("event") == "kong_in"}
    assert len(found) == 1
    ((name, cp),) = found.items()
    assert cp["level"] == 0 and 0 < cp["at"] < 60
    assert game.state_path(name).read_bytes() == b"estado gravado"


def test_the_same_find_is_not_recorded_twice(tmp_path):
    game, env = _event_env(tmp_path)
    for seed in range(3):
        env.reset(seed=seed)
        _run(env)
    assert sum(cp.get("event") == "kong_in" for cp in campaign.checkpoints(game).values()) == 1


def test_event_share_puts_that_fraction_of_the_level_on_the_finds(tmp_path):
    game, env = _event_env(tmp_path, event_share=0.25)
    env.reset(seed=0)
    _run(env)
    pool = campaign.training_pool(game)
    found = [s for s in pool if "achado" in s]
    assert found and len(found) * 4 == len(pool)


def test_finds_do_not_take_the_place_of_progress_starts(tmp_path):
    game, env = _event_env(tmp_path)
    env.reset(seed=0)
    _run(env)
    assert not any("achado" in s for s in campaign.training_pool(game))


def test_event_terms_must_name_rewards(tmp_path):
    with pytest.raises(g.GameError, match="event_terms"):
        _game(tmp_path, ["f1.State"], campaign={**CAMPAIGN, "event_terms": ["nada"]})


def test_emulator_role_follows_the_game_json_without_restarting(tmp_path):
    game = _deaths_game(tmp_path, [(520, 40)])
    game.campaign = replace(game.campaign, roles=("start", "start"))
    starts = campaign.RoleStarts(game, 1)
    starts()
    assert starts.role_now == "start"
    game.campaign = replace(game.campaign, roles=("start", "hotspot"))
    assert starts() == ["f1-auto400.State", "f1-auto200.State"] and starts.role_now == "hotspot"


def test_explorer_starts_where_the_furthest_do_and_is_not_cut_for_standing_still(tmp_path):
    game = _focused_game(tmp_path, 0.0, count=2)
    game.campaign = replace(game.campaign, roles=("explore",))
    starts = campaign.RoleStarts(game, 0)
    assert starts() == campaign.role_pool(game, "furthest", passed=0)[1]
    assert starts.role_now == "explore" and starts.patient
    game.campaign = replace(game.campaign, roles=("furthest",))
    starts()
    assert not starts.patient


def test_emulator_with_a_persona_starts_where_its_role_says_and_shows_its_name(tmp_path):
    game = _deaths_game(tmp_path, [(520, 40)])
    game.personas = (g.Persona("teimoso", "Teimoso", "hotspot", (("progress", 2.0),), "#b48cff"),)
    game.campaign = replace(game.campaign, roles=("teimoso",))
    starts = campaign.RoleStarts(game, 0)
    assert starts() == campaign.role_pool(game, "hotspot", passed=0)[1]
    assert starts.role_now == "hotspot" and starts.persona_now is game.personas[0] and not starts.patient
    assert starts.badge == {"id": "teimoso", "label": "Teimoso", "color": "#b48cff"}
    game.campaign = replace(game.campaign, roles=("start",))
    starts()
    assert starts.badge is None


def _archive_env(tmp_path, end, **camp):
    rewards = [
        {"id": "progress", "kind": "progress", "weight": 1},
        {"id": "cells", "kind": "visit", "at": ["x"], "every": 100, "weight": 0.1},
    ]
    camp = {**CAMPAIGN, "checkpoint_every": 5000, "archive_term": "cells", **camp}
    game = _game(tmp_path, ["f1.State"], levels_passed=0, campaign=camp, end=end, rewards=rewards)
    env = GameEnv(SavingLink(), game, max_steps=400)
    env.on_step = campaign.CheckpointRecorder(game)
    env.start_pool = ["f1.State"]
    return game, env


def test_cell_the_ai_survives_in_becomes_a_start_of_the_archive(tmp_path):
    game, env = _archive_env(tmp_path, [{"when": "progress >= 1000", "outcome": "finished"}])
    env.reset(seed=0)
    _run(env)
    cells = archive.archive_for(game).cells(0)
    assert len(cells) >= 2
    name = cells[-1]["states"][0]["name"]
    assert name.startswith("celulas/f1-cel")
    assert game.state_path(name).read_bytes() == b"estado gravado"
    assert campaign.level_index(game, name) == 0


def test_cell_entered_right_before_dying_is_not_archived(tmp_path):
    game, env = _archive_env(tmp_path, [{"when": "progress >= 300", "outcome": "failed"}])
    env.reset(seed=0)
    _run(env)
    assert archive.archive_for(game).cells(0) == []


def test_archive_start_continues_counting_progress_from_where_it_was_saved(tmp_path):
    game, env = _archive_env(tmp_path, [{"when": "progress >= 1000", "outcome": "finished"}])
    env.reset(seed=0)
    _run(env)
    furthest = max(archive.archive_for(game).cells(0), key=lambda c: c["at"])
    recorder = campaign.CheckpointRecorder(game)
    env.on_step = recorder
    env.begin(furthest["states"][0]["name"], env.last_frame)
    env.step(1)
    assert recorder._base == furthest["at"]


def _filled_archive(tmp_path, spots):
    folder = tmp_path / "states" / archive.FOLDER
    folder.mkdir(parents=True)
    cells = archive.CellArchive(folder)
    for i, at in enumerate(spots):
        staged = tmp_path / f"s{i}.State"
        staged.write_bytes(b"estado")
        cells.add(0, (i,), at, 0.0, staged, 3, "f1")
    return cells


def test_archive_prefers_the_cell_least_practiced(tmp_path):
    cells = _filled_archive(tmp_path, [100, 200])
    for _ in range(50):
        cells.seen(0, (0,))
    rng = random.Random(0)
    picks = [cells.pick(0, 800, rng) for _ in range(200)]
    assert picks.count("celulas/f1-cel1-0.State") > 2 * picks.count("celulas/f1-cel0-0.State")


def test_archive_only_starts_near_the_furthest_cell(tmp_path):
    cells = _filled_archive(tmp_path, [100, 2000])
    rng = random.Random(0)
    assert {cells.pick(0, 800, rng) for _ in range(30)} == {"celulas/f1-cel1-0.State"}


def test_archive_keeps_at_most_the_variants_per_cell(tmp_path):
    cells = _filled_archive(tmp_path, [100])
    for i in range(5):
        staged = tmp_path / f"v{i}.State"
        staged.write_bytes(b"estado")
        cells.add(0, (0,), 100, 0.0, staged, 3, "f1")
    assert len(cells.cells(0)[0]["states"]) == 3


def test_archive_term_must_be_a_visit_reward():
    with pytest.raises(g.GameError, match="archive_term"):
        make_game(campaign={**CAMPAIGN, "archive_term": "progress"})


def test_emulator_with_the_archive_role_starts_from_an_archived_cell(tmp_path):
    game, env = _archive_env(tmp_path, [{"when": "progress >= 1000", "outcome": "finished"}])
    assert campaign.role_pool(game, "archive", passed=0)[0] == "mix"
    env.reset(seed=0)
    _run(env)
    role, pool = campaign.role_pool(game, "archive", passed=0)
    assert role == "archive" and pool[0].startswith("celulas/")


def test_archive_takes_cells_from_many_emulators_at_once(tmp_path):
    cells = _filled_archive(tmp_path, [])

    def fill(t):
        for i in range(20):
            staged = tmp_path / f"t{t}-{i}.State"
            staged.write_bytes(b"estado")
            cells.add(0, (t, i), 100.0 * i, 0.0, staged, 3, "f1")

    threads = [threading.Thread(target=fill, args=(t,)) for t in range(12)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(cells.cells(0)) == 240
    assert (
        len(json.loads((tmp_path / "states" / archive.FOLDER / archive.INDEX).read_text("utf-8"))["cells"])
        == 240
    )
