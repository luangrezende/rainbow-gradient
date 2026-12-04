"""Vários EmuHawk andando juntos no mesmo treino."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from typing import Any

import numpy as np
from stable_baselines3.common.vec_env import DummyVecEnv

from snes_gym.bridge.link import LinkError

Recover = Callable[[int, str], None]


class ThreadedVecEnv(DummyVecEnv):
    """Cada EmuHawk é um processo próprio e a espera pelo frame libera o GIL: threads bastam para os jogos
    emularem ao mesmo tempo, sem levar o ambiente para outro processo Python.

    Com `recover`, um EmuHawk que para de responder é reaberto e o episódio dele termina truncado, sem derrubar
    o treino dos outros."""

    def __init__(self, env_fns: list[Any], recover: Recover | None = None) -> None:
        super().__init__(env_fns)
        self.recover = recover
        self.restarts = 0
        self._pool = ThreadPoolExecutor(max_workers=self.num_envs, thread_name_prefix="env")

    def _step_one(self, i: int) -> None:
        try:
            obs, self.buf_rews[i], terminated, truncated, self.buf_infos[i] = self.envs[i].step(
                self.actions[i]
            )
        except LinkError as exc:
            if self.recover is None:
                raise
            self._reopen(i, f"{type(exc).__name__}: {exc}")
            return
        self.buf_dones[i] = terminated or truncated
        self.buf_infos[i]["TimeLimit.truncated"] = truncated and not terminated
        if self.buf_dones[i]:
            self.buf_infos[i]["terminal_observation"] = obs
            obs, self.reset_infos[i] = self.envs[i].reset()
        self._save_obs(i, obs)

    def _reopen(self, i: int, error: str) -> None:
        assert self.recover is not None
        self.recover(i, error)
        self.restarts += 1
        obs, self.reset_infos[i] = self.envs[i].reset()
        self.buf_rews[i], self.buf_dones[i] = 0.0, True
        self.buf_infos[i] = {
            "TimeLimit.truncated": True,
            "terminal_observation": obs,
            "emulator_restart": error,
        }
        self._save_obs(i, obs)

    def step_wait(self) -> Any:
        list(self._pool.map(self._step_one, range(self.num_envs)))
        return self._obs_from_buf(), np.copy(self.buf_rews), np.copy(self.buf_dones), deepcopy(self.buf_infos)

    def close(self) -> None:
        self._pool.shutdown(wait=True)
        super().close()
