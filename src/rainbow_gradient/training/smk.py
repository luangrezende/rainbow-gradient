"""Treino e avaliação reais no Super Mario Kart (Time Trial, Mario Circuit 1).

Velocidade acima de 100% só aqui (treino controlado). Corrida contra humano nunca usa isto.
"""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from rainbow_gradient.bridge.launcher import EmuHawkInstance
from rainbow_gradient.games.catalog import SMK_PERCEPTION
from rainbow_gradient.games.race_env import EnvConfig, RaceEnv
from rainbow_gradient.games.ram_progress import MemoryMap, RamProgressSource
from rainbow_gradient.games.smk.adapter import TIME_TRIAL, SuperMarioKart
from rainbow_gradient.learning.reward import OracleConfig, RewardWeights
from rainbow_gradient.perception.pipeline import PerceptionConfig
from rainbow_gradient.settings import Settings, data_home

REPO = Path(__file__).resolve().parents[3]
MEMORY_MAP = REPO / "configs" / "memory-maps" / "smk-mario-circuit-1.toml"
START_STATE = "smk-mc1-tt-go.State"
GRID_STATE = "smk-mc1-tt-start.State"
CHECKPOINTS_PER_LAP = 30
ASPHALT_SURFACE = 64
# Da ordem do ganho típico de progresso por passo no asfalto (~0,35). Sozinha não basta: entre os checkpoints 18 e 22
# da Mario Circuit 1 a reta pela areia é mais curta que o asfalto, então o progresso feito na areia também não é pago.
OFFROAD_PENALTY = 0.30


@dataclass(slots=True)
class SmkRunConfig:
    speed_percent: int = 800
    curriculum: bool = True
    action_repeat: int = 4
    max_steps: int = 1500
    perception: PerceptionConfig = SMK_PERCEPTION
    oracle: OracleConfig = field(
        default_factory=lambda: OracleConfig(
            weights=RewardWeights(offroad=-OFFROAD_PENALTY, offroad_progress=0.0),
            checkpoints_per_lap=CHECKPOINTS_PER_LAP,
            laps_to_finish=5,
            stall_steps=40,
            stuck_steps=150,
            max_step_delta=0.1,
        )
    )


def with_offroad_penalty(run: SmkRunConfig, penalty: float) -> SmkRunConfig:
    """Mesma configuração com outra penalidade por passo na areia (valor positivo; vira negativo na recompensa)."""
    if penalty < 0:
        raise ValueError("informe a penalidade como número positivo")
    run.oracle = replace(run.oracle, weights=replace(run.oracle.weights, offroad=-penalty))
    return run


CURRICULUM_PATTERN = "smk-mc1-tt-cp*.State"


def start_states(run: SmkRunConfig, states_dir: Path | None = None) -> list[str]:
    """Largadas sorteadas a cada episódio: o GO em dobro e, com currículo, os pontos no meio da pista
    (antes do trecho que a policy ainda erra). Corrida contra humano nunca usa isto."""
    folder = states_dir or data_home() / "states"
    go = str(folder / START_STATE)
    picks = [go, go]
    if run.curriculum:
        picks += [str(p) for p in sorted(folder.glob(CURRICULUM_PATTERN))]
    return picks if len(picks) > 2 else [go]


def open_env(run: SmkRunConfig, workdir: Path, chromeless: bool = False) -> tuple[EmuHawkInstance, RaceEnv]:
    s = Settings.load()
    state = data_home() / "states" / START_STATE
    if not state.is_file():
        raise FileNotFoundError(f"savestate de largada ausente: {state} (rode o preparo do SMK)")
    inst = EmuHawkInstance(Path(s.emuhawk_path), Path(s.rom_path), workdir, player=1, chromeless=chromeless)
    link = inst.start()
    assert link.hello is not None
    if link.hello.system_id != "SNES":
        inst.stop()
        raise RuntimeError(f"a ROM configurada é {link.hello.system_id}, não SNES")
    progress = RamProgressSource(load_memory_map(link.hello.rom_hash))
    if run.speed_percent != 100:
        link.set_speed(run.speed_percent)
    cfg = EnvConfig(
        mode=TIME_TRIAL,
        player=1,
        action_repeat=run.action_repeat,
        max_steps=run.max_steps,
        start_states=start_states(run),
        perception=run.perception,
        oracle=run.oracle,
    )
    return inst, RaceEnv(link, progress, SuperMarioKart(), cfg)


@dataclass(slots=True)
class EpisodeStats:
    reward: float
    best_progress: float
    laps: int
    steps: int
    outcome: str
    flags: dict[str, int]


def run_episode(env: RaceEnv, act: Callable[[np.ndarray], int], seed: int) -> EpisodeStats:
    obs, _ = env.reset(seed=seed)
    total, steps, info = 0.0, 0, {}
    while True:
        obs, r, terminated, truncated, info = env.step(act(obs))
        total += r
        steps += 1
        if terminated or truncated:
            break
    return EpisodeStats(
        total,
        float(info["best_progress"]),
        int(info["laps"]),
        steps,
        str(info.get("outcome", "")),
        dict(env.oracle.flag_counts),
    )


def summarize(rows: list[EpisodeStats]) -> dict[str, Any]:
    prog = [r.best_progress for r in rows]
    return {
        "episodes": len(rows),
        "progress_median": round(statistics.median(prog), 4),
        "progress_min": round(min(prog), 4),
        "progress_max": round(max(prog), 4),
        "checkpoints_median": round(statistics.median(prog) * CHECKPOINTS_PER_LAP, 1),
        "laps_max": max(r.laps for r in rows),
        "reward_median": round(statistics.median(r.reward for r in rows), 2),
        "steps_median": statistics.median(r.steps for r in rows),
        "outcomes": {o: sum(r.outcome == o for r in rows) for o in {r.outcome for r in rows}},
    }


def baseline_policy(name: str, env: RaceEnv, seed: int) -> Callable[[np.ndarray], int]:
    actions = env.game.actions  # type: ignore[attr-defined]
    if name == "random":
        rng = np.random.default_rng(seed)
        return lambda _obs: int(rng.integers(len(actions)))
    if name == "accelerate":
        idx = next(i for i, a in enumerate(actions) if a.steer == 0 and a.throttle == "acelera")
        return lambda _obs: idx
    raise ValueError(name)


def write_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def latest_baselines() -> dict[str, float]:
    """Mediana de checkpoints das baselines já medidas (relatórios em <dados>/reports); vazio se nunca rodaram."""
    out: dict[str, float] = {}
    reports = data_home() / "reports"
    for name in ("accelerate", "random"):
        files = sorted(reports.glob(f"smk-baseline-{name}-*.json"), key=lambda p: p.stat().st_mtime)
        if files:
            out[name] = float(json.loads(files[-1].read_text(encoding="utf-8"))["checkpoints_median"])
    return out


def run_config_dict(run: SmkRunConfig) -> dict[str, Any]:
    return asdict(run)


def load_memory_map(rom_sha1: str) -> MemoryMap:
    return MemoryMap.load(MEMORY_MAP, rom_sha1)


def now_tag() -> str:
    return time.strftime("%Y%m%d-%H%M%S")
