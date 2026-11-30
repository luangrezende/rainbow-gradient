"""Neuroevolução sem backpropagation na policy (Evolution Mode).

A policy é uma MLP pequena sobre características de um encoder congelado; só os pesos da MLP evoluem.
Fitness = média de vários episódios com as mesmas sementes para todos da geração (comparação justa, sem
premiar uma volta sortuda).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import gymnasium as gym
import numpy as np


class PoolingEncoder:
    """Encoder visual congelado: média em blocos e normalização. Sem parâmetro treinável."""

    def __init__(self, block: int = 6) -> None:
        self.block = block

    def __call__(self, obs: np.ndarray) -> np.ndarray:
        c, h, w = obs.shape
        b = self.block
        trimmed = obs[:, : h - h % b, : w - w % b].astype(np.float32)
        pooled = trimmed.reshape(c, h // b, b, w // b, b).mean(axis=(2, 4))
        return (pooled.ravel() / 127.5) - 1.0


def identity_encoder(obs: np.ndarray) -> np.ndarray:
    return np.asarray(obs, dtype=np.float32).ravel()


class MlpPolicy:
    def __init__(
        self,
        sizes: tuple[int, ...],
        encoder: Callable[[np.ndarray], np.ndarray] = identity_encoder,
        rng: np.random.Generator | None = None,
    ) -> None:
        self.sizes = sizes
        self.encoder = encoder
        rng = rng or np.random.default_rng()
        self.layers = [
            (rng.normal(0, 1 / np.sqrt(i), (i, o)).astype(np.float32), np.zeros(o, np.float32))
            for i, o in zip(sizes[:-1], sizes[1:], strict=True)
        ]

    @property
    def size(self) -> int:
        return sum(w.size + b.size for w, b in self.layers)

    def get_vector(self) -> np.ndarray:
        return np.concatenate([np.concatenate([w.ravel(), b]) for w, b in self.layers])

    def set_vector(self, vec: np.ndarray) -> None:
        if vec.size != self.size:
            raise ValueError(f"vetor com {vec.size} pesos, a rede tem {self.size}")
        at = 0
        for i, (w, b) in enumerate(self.layers):
            nw = vec[at : at + w.size].reshape(w.shape)
            at += w.size
            nb = vec[at : at + b.size]
            at += b.size
            self.layers[i] = (nw.astype(np.float32), nb.astype(np.float32))

    def logits(self, obs: np.ndarray) -> np.ndarray:
        x = self.encoder(obs)
        for i, (w, b) in enumerate(self.layers):
            x = x @ w + b
            if i < len(self.layers) - 1:
                x = np.tanh(x)
        return x

    def act(self, obs: np.ndarray) -> int:
        return int(np.argmax(self.logits(obs)))


@dataclass(slots=True)
class EvolutionConfig:
    method: str = "genetic"
    population: int = 40
    generations: int = 30
    episodes_per_eval: int = 3
    max_steps: int = 500
    seed: int = 0
    sigma: float = 0.2
    sigma_stagnant: float = 0.5
    stagnation_generations: int = 8
    elite: int = 6
    newcomers: int = 4
    crossover_rate: float = 0.5
    es_mu: int = 8


@dataclass(slots=True)
class GenerationRecord:
    generation: int
    best: float
    median: float
    mean: float
    worst: float
    sigma: float
    mode: str


@dataclass(slots=True)
class EvolutionState:
    generation: int = 0
    population: list[np.ndarray] = field(default_factory=list)
    center: np.ndarray | None = None
    champion: np.ndarray | None = None
    champion_fitness: float = -np.inf
    stagnant: int = 0
    history: list[GenerationRecord] = field(default_factory=list)


def evaluate(
    policy: MlpPolicy, vec: np.ndarray, env: gym.Env[Any, Any], seeds: list[int], max_steps: int
) -> float:
    policy.set_vector(vec)
    total = 0.0
    for s in seeds:
        obs, _ = env.reset(seed=s)
        for _ in range(max_steps):
            obs, r, terminated, truncated, _ = env.step(policy.act(obs))
            total += float(r)
            if terminated or truncated:
                break
    return total / len(seeds)


class Evolver:
    def __init__(self, cfg: EvolutionConfig, make_policy: Callable[[np.random.Generator], MlpPolicy]) -> None:
        if cfg.method not in ("genetic", "es"):
            raise ValueError("método deve ser genetic ou es")
        if cfg.elite + cfg.newcomers >= cfg.population or cfg.es_mu >= cfg.population:
            raise ValueError("população pequena demais para elite/novatos/mu")
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.policy = make_policy(self.rng)
        self._fresh = lambda: make_policy(self.rng).get_vector()
        self.state = EvolutionState()
        w = np.log(cfg.es_mu + 0.5) - np.log(np.arange(1, cfg.es_mu + 1))
        self._es_weights = w / w.sum()

    def _sigma(self) -> tuple[float, str]:
        if self.state.stagnant >= self.cfg.stagnation_generations:
            return self.cfg.sigma_stagnant, "shake"
        return self.cfg.sigma, "normal"

    def _next_population(self, fitness: np.ndarray) -> list[np.ndarray]:
        cfg, pop = self.cfg, self.state.population
        sigma, _ = self._sigma()
        order = np.argsort(fitness, kind="stable")[::-1]
        if cfg.method == "es":
            top = np.stack([pop[i] for i in order[: cfg.es_mu]])
            self.state.center = self._es_weights @ top
            return [self.state.center.copy()] + [
                self.state.center
                + sigma * self.rng.standard_normal(self.state.center.size).astype(np.float32)
                for _ in range(cfg.population - 1)
            ]
        elite = [pop[i].copy() for i in order[: cfg.elite]]
        children: list[np.ndarray] = list(elite)
        children += [self._fresh() for _ in range(cfg.newcomers)]
        while len(children) < cfg.population:
            a = elite[self.rng.integers(len(elite))]
            child = a.copy()
            if self.rng.random() < cfg.crossover_rate:
                b = elite[self.rng.integers(len(elite))]
                take = self.rng.random(child.size) < 0.5
                child[take] = b[take]
            child += sigma * self.rng.standard_normal(child.size).astype(np.float32)
            children.append(child)
        return children

    def run(
        self,
        env: gym.Env[Any, Any],
        on_generation: Callable[[GenerationRecord], None] | None = None,
        checkpoint: Path | None = None,
    ) -> EvolutionState:
        cfg, st = self.cfg, self.state
        if not st.population:
            st.population = [self._fresh() for _ in range(cfg.population)]
        while st.generation < cfg.generations:
            seeds = [int(x) for x in self.rng.integers(0, 2**31 - 1, cfg.episodes_per_eval)]
            fitness = np.array([evaluate(self.policy, v, env, seeds, cfg.max_steps) for v in st.population])
            best_i = int(np.argmax(fitness))
            if fitness[best_i] > st.champion_fitness:
                st.champion_fitness = float(fitness[best_i])
                st.champion = st.population[best_i].copy()
                st.stagnant = 0
            else:
                st.stagnant += 1
            sigma, mode = self._sigma()
            rec = GenerationRecord(
                st.generation,
                float(fitness.max()),
                float(np.median(fitness)),
                float(fitness.mean()),
                float(fitness.min()),
                sigma,
                mode,
            )
            st.history.append(rec)
            if on_generation:
                on_generation(rec)
            st.population = self._next_population(fitness)
            st.generation += 1
            if checkpoint is not None:
                self.save(checkpoint)
        return st

    def save(self, path: Path) -> None:
        st = self.state
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp.npz")
        np.savez_compressed(
            tmp,
            population=np.stack(st.population),
            center=st.center if st.center is not None else np.zeros(0, np.float32),
            champion=st.champion if st.champion is not None else np.zeros(0, np.float32),
            rng=np.frombuffer(json.dumps(self.rng.bit_generator.state).encode(), dtype=np.uint8),
            meta=np.frombuffer(
                json.dumps(
                    {
                        "generation": st.generation,
                        "champion_fitness": st.champion_fitness,
                        "stagnant": st.stagnant,
                        "history": [asdict(h) for h in st.history],
                        "config": asdict(self.cfg),
                        "policy_sizes": list(self.policy.sizes),
                    }
                ).encode(),
                dtype=np.uint8,
            ),
        )
        tmp.replace(path)

    def load(self, path: Path) -> None:
        with np.load(path) as data:
            meta = json.loads(bytes(data["meta"]).decode())
            if tuple(meta["policy_sizes"]) != self.policy.sizes:
                raise ValueError("checkpoint de outra arquitetura de policy")
            self.rng.bit_generator.state = json.loads(bytes(data["rng"]).decode())
            st = self.state
            st.population = list(data["population"])
            st.center = data["center"] if data["center"].size else None
            st.champion = data["champion"] if data["champion"].size else None
        st.generation = meta["generation"]
        st.champion_fitness = meta["champion_fitness"]
        st.stagnant = meta["stagnant"]
        st.history = [GenerationRecord(**h) for h in meta["history"]]
