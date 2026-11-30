from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import gymnasium as gym
import numpy as np

from rainbow_gradient.core.contracts import ControllerCommand, EpisodeOutcome, Frame, GameAdapter
from rainbow_gradient.learning.reward import OracleConfig, RaceSignals, RewardOracle
from rainbow_gradient.perception.pipeline import FrameStack, PerceptionConfig, preprocess


class EmulatorLink(Protocol):
    def step(self, command: ControllerCommand, repeat: int = 1) -> tuple[Frame, Any]: ...

    def load_state(self, path: str) -> Frame: ...

    def read_memory(self, domain: str, address: int, kind: str) -> float: ...


class ProgressSource(Protocol):
    def read(self, reader: Any) -> RaceSignals: ...


@dataclass(slots=True)
class EnvConfig:
    mode: str = "time-trial"
    player: int = 1
    action_repeat: int = 4
    max_steps: int = 3000
    start_states: list[str] = field(default_factory=list)
    perception: PerceptionConfig = field(default_factory=PerceptionConfig)
    oracle: OracleConfig = field(default_factory=OracleConfig)


class RaceEnv(gym.Env[np.ndarray, int]):
    """Ambiente de treino controlado (savestate para reset). Nunca usar numa corrida contra humano.

    A observação é só a pilha de frames da viewport do jogador. Os sinais do RewardOracle vão em ``info``
    para auditoria; nenhum algoritmo deste projeto os usa como entrada da policy.
    """

    metadata = {"render_modes": []}

    def __init__(
        self, link: EmulatorLink, progress: ProgressSource, game: GameAdapter, config: EnvConfig
    ) -> None:
        if not config.start_states:
            raise ValueError("o treino precisa de ao menos um savestate inicial")
        self.link, self.progress, self.game, self.cfg = link, progress, game, config
        self.viewport = game.viewport(config.mode, config.player)
        self.observation_space = gym.spaces.Box(0, 255, config.perception.shape, dtype=np.uint8)
        self.action_space = gym.spaces.Discrete(game.action_count)
        self.oracle = RewardOracle(config.oracle)
        self._stack = FrameStack(config.perception)
        self._steps = 0
        self._prev_emu_frame = 0
        self.last_frame: Frame | None = None
        self._start_name = ""

    def _observe(self, frame: Frame) -> np.ndarray:
        return preprocess(frame.pixels, self.viewport, self.cfg.perception)

    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        state = self.cfg.start_states[int(self.np_random.integers(len(self.cfg.start_states)))]
        frame = self.link.load_state(state)
        self.last_frame = frame
        signals = self.progress.read(self.link)
        self.oracle.reset(signals.lap_progress, signals.before_start)
        self._start_name = Path(state).stem
        self._steps = 0
        self._prev_emu_frame = frame.emu_frame
        obs = self._stack.reset(self._observe(frame))
        return obs, {"start_state": state, "emu_frame": frame.emu_frame}

    def step(self, action: int) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        command = self.game.decode_action(int(action), self.cfg.player)
        frame, reply = self.link.step(command, self.cfg.action_repeat)
        self.last_frame = frame
        signals = self.progress.read(self.link)
        result = self.oracle.step(signals)
        self._steps += 1
        advanced = frame.emu_frame - self._prev_emu_frame
        self._prev_emu_frame = frame.emu_frame
        truncated = self._steps >= self.cfg.max_steps or result.stuck
        obs = self._stack.push(self._observe(frame))
        info: dict[str, Any] = {
            "reward_terms": result.reward.terms,
            "flags": sorted(result.flags),
            "laps": self.oracle.laps,
            "best_progress": self.oracle.best_progress,
            "emu_frame": frame.emu_frame,
            "frames_advanced": advanced,
            "lagged": frame.lagged,
            "surface": signals.surface,
            "start": self._start_name,
        }
        if result.terminated:
            info["outcome"] = EpisodeOutcome.FINISHED.value
        elif result.stuck:
            info["outcome"] = EpisodeOutcome.TIMEOUT.value
        elif truncated:
            info["outcome"] = EpisodeOutcome.TRUNCATED.value
        return obs, result.reward.total, result.terminated, truncated, info
