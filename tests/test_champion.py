import json

from rainbow_gradient.training import champion
from rainbow_gradient.training.champion import RaceMetrics, is_better


def m(finished=True, steps=1000, offroad=100, cps=152.0):
    return RaceMetrics(finished, 5 if finished else 2, cps, steps, offroad)


def test_finishing_beats_not_finishing_and_more_checkpoints_break_ties_when_neither_finishes():
    assert is_better(m(), m(finished=False))
    assert not is_better(m(finished=False), m())
    assert is_better(m(finished=False, cps=80), m(finished=False, cps=60))


def test_faster_race_wins_but_sand_is_charged_half_a_second_per_percent():
    assert is_better(m(steps=900), m(steps=1000))
    # 900 passos = 60 s com 30% de areia (+15 s) perde para 1000 passos = 66,7 s com 10% (+5 s)
    assert not is_better(m(steps=900, offroad=270), m(steps=1000, offroad=100))


def test_median_race_ignores_the_luckiest_and_the_worst_run():
    best, mid, worst = m(steps=900), m(steps=1000), m(finished=False, cps=40)
    assert champion.median_race([best, worst, mid]) == mid


def test_promotion_keeps_previous_version_for_rollback(tmp_path, monkeypatch):
    monkeypatch.setenv("RAINBOW_GRADIENT_HOME", str(tmp_path))
    results = iter([m(steps=1100), m(steps=1200), m(steps=1000)])
    monkeypatch.setattr(champion, "evaluate", lambda path, max_steps=1600, races=3: next(results))
    for name in ("a", "b", "c"):
        (tmp_path / f"{name}.zip").write_bytes(name.encode())

    assert champion.consider(str(tmp_path / "a.zip"), "a")["promoted"]
    assert not champion.consider(str(tmp_path / "b.zip"), "b")["promoted"], "mais lento não vira campeão"
    assert champion.consider(str(tmp_path / "c.zip"), "c")["promoted"]

    folder = tmp_path / "rivals" / "smk-mc1"
    meta = json.loads((folder / "champion.json").read_text(encoding="utf-8"))
    assert meta["version"] == 2 and meta["source"] == "c"
    assert (folder / "champion.zip").read_bytes() == b"c"
    assert (folder / "champion-v1.zip").read_bytes() == b"a"
    assert [h["source"] for h in meta["history"]] == ["a", "c"]
