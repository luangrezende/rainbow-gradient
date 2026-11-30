"""Campeão (o "Rival"): o modelo que a gente usa para assistir, continuar treinando e correr contra você.

Só vira campeão quem é melhor medido no jogo: corridas completas largando do GO, ação mais provável. A inferência na
GPU não é bit a bit reprodutível e uma decisão apertada pode virar, então cada avaliação faz algumas corridas e usa a
mediana. Cada promoção guarda a versão anterior para voltar atrás.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rainbow_gradient.settings import data_home

FRAMES_PER_STEP = 4
FPS = 60.0
# Cada ponto percentual de areia pesa meio segundo: um modelo mais rápido que pisa muito mais na areia não ganha.
SAND_SECONDS_PER_PERCENT = 0.5


def rival_dir() -> Path:
    return data_home() / "rivals" / "smk-mc1"


@dataclass(frozen=True, slots=True)
class RaceMetrics:
    finished: bool
    laps: int
    checkpoints: float
    steps: int
    offroad_steps: int

    @property
    def race_seconds(self) -> float:
        return self.steps * FRAMES_PER_STEP / FPS

    @property
    def sand_percent(self) -> float:
        return 100.0 * self.offroad_steps / max(1, self.steps)

    @property
    def score(self) -> float:
        """Menor é melhor; só comparável entre corridas terminadas."""
        return self.race_seconds + SAND_SECONDS_PER_PERCENT * self.sand_percent


def is_better(candidate: RaceMetrics, champion: RaceMetrics | None) -> bool:
    if champion is None:
        return candidate.finished or candidate.checkpoints > 0
    if candidate.finished != champion.finished:
        return candidate.finished
    if not candidate.finished:
        return candidate.checkpoints > champion.checkpoints
    return candidate.score < champion.score


EVAL_RACES = 3


def median_race(races: list[RaceMetrics]) -> RaceMetrics:
    """A corrida do meio na ordem de qualidade (terminou, depois score); com 3 corridas, ignora a melhor e a pior."""
    ranked = sorted(races, key=lambda r: (not r.finished, r.score if r.finished else -r.checkpoints))
    return ranked[len(ranked) // 2]


def evaluate(model_path: str, max_steps: int = 1600, races: int = EVAL_RACES) -> RaceMetrics:
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import SmkRunConfig, now_tag, open_env

    model = PPO.load(model_path, device="auto")
    inst, env = open_env(
        SmkRunConfig(speed_percent=800, max_steps=max_steps, curriculum=False),
        data_home() / "instances" / f"eval-champion-{now_tag()}",
    )
    results: list[RaceMetrics] = []
    try:
        for race in range(races):
            offroad, steps, info = 0, 0, {}
            obs, _ = env.reset(seed=race)
            while True:
                obs, _, term, trunc, info = env.step(int(model.predict(obs, deterministic=True)[0]))
                steps += 1
                offroad += "offroad" in info["flags"]
                if term or trunc:
                    break
            results.append(
                RaceMetrics(
                    info.get("outcome") == "finished",
                    int(info["laps"]),
                    round(float(info["best_progress"]) * 30, 1),
                    steps,
                    offroad,
                )
            )
    finally:
        inst.stop()
    return median_race(results)


def current() -> dict[str, Any] | None:
    meta = rival_dir() / "champion.json"
    return json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else None


def champion_model() -> Path | None:
    path = rival_dir() / "champion.zip"
    return path if path.is_file() else None


def consider(model_path: str, source: str, name: str = "Rival") -> dict[str, Any]:
    """Avalia o candidato e promove se for melhor que o campeão; devolve o veredito com as duas medidas."""
    candidate = evaluate(model_path)
    champ = current()
    if champ and champ.get("eval_races", 1) < EVAL_RACES:
        # Campeão medido com menos corridas que o candidato: remede nas mesmas condições antes de comparar.
        remeasured = evaluate(str(rival_dir() / "champion.zip"))
        champ["metrics"] = asdict(remeasured)
        champ["metrics_view"] = {
            **asdict(remeasured),
            "race_seconds": round(remeasured.race_seconds, 1),
            "sand_percent": round(remeasured.sand_percent, 1),
        }
        champ["eval_races"] = EVAL_RACES
        (rival_dir() / "champion.json").write_text(
            json.dumps(champ, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    champ_metrics = RaceMetrics(**champ["metrics"]) if champ else None
    promoted = is_better(candidate, champ_metrics)
    verdict: dict[str, Any] = {
        "model": model_path,
        "candidate": {
            **asdict(candidate),
            "race_seconds": round(candidate.race_seconds, 1),
            "sand_percent": round(candidate.sand_percent, 1),
        },
        "champion_before": champ["metrics_view"] if champ else None,
        "promoted": promoted,
    }
    if promoted:
        folder = rival_dir()
        folder.mkdir(parents=True, exist_ok=True)
        version = (champ["version"] + 1) if champ else 1
        if champ:
            shutil.copy2(folder / "champion.zip", folder / f"champion-v{champ['version']}.zip")
        shutil.copy2(model_path, folder / "champion.zip")
        history = (champ.get("history", []) if champ else []) + [
            {"version": version, "source": source, "promoted_at": time.time(), **verdict["candidate"]}
        ]
        (folder / "champion.json").write_text(
            json.dumps(
                {
                    "name": champ["name"] if champ else name,
                    "version": version,
                    "source": source,
                    "promoted_at": time.time(),
                    "metrics": asdict(candidate),
                    "metrics_view": verdict["candidate"],
                    "eval_races": EVAL_RACES,
                    "history": history,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return verdict
