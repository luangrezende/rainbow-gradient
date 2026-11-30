"""Contrato Gymnasium com emulador falso (infraestrutura; não prova nada sobre o MK64 real)."""

import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from rainbow_gradient.core.contracts import Frame
from rainbow_gradient.games.mk64.adapter import MarioKart64
from rainbow_gradient.games.mk64.env import EnvConfig, MarioKart64Env
from rainbow_gradient.learning.reward import OracleConfig, RaceSignals
from rainbow_gradient.perception.pipeline import PerceptionConfig


class FakeLink:
    """Pista circular: acelerar avança 0.004 por frame; sem A o kart para."""

    def __init__(self):
        self.pos, self.frame, self.commands = 0.0, 0, []

    def _frame(self):
        px = np.full((240, 320, 3), int(self.pos * 255), np.uint8)
        return Frame(px, self.frame, self.frame, False, 0)

    def load_state(self, path):
        self.pos, self.frame = 0.0, 0
        return self._frame()

    def step(self, command, repeat=1):
        self.commands.append(command)
        for _ in range(repeat):
            self.frame += 1
            if command.buttons.get("A"):
                self.pos = (self.pos + 0.004) % 1.0
        return self._frame(), None

    def read_memory(self, domain, address, kind):
        raise AssertionError("o ambiente não deve ler memória direto")


class FakeProgress:
    def read(self, link):
        return RaceSignals(link.pos)


def _env(**kw):
    cfg = EnvConfig(
        start_states=["fixture.state"],
        perception=PerceptionConfig(stack=2),
        oracle=OracleConfig(laps_to_finish=1),
        **kw,
    )
    return MarioKart64Env(FakeLink(), FakeProgress(), MarioKart64(), cfg)


def test_passes_gymnasium_env_checker():
    check_env(_env(max_steps=50), skip_render_check=True)


def test_accelerating_policy_finishes_and_idle_policy_does_not():
    env = _env(max_steps=400)
    accel = next(i for i, a in enumerate(env.game.actions) if a.throttle.value == "accel" and a.steer == 0)
    coast = next(i for i, a in enumerate(env.game.actions) if a.throttle.value == "coast" and a.steer == 0)
    env.reset(seed=1)
    ret, terminated = 0.0, False
    while not terminated:
        _, r, terminated, truncated, info = env.step(accel)
        ret += r
        assert not truncated
    assert info["outcome"] == "finished" and info["laps"] == 1
    env.reset(seed=1)
    idle = 0.0
    for _ in range(50):
        _, r, _, _, _ = env.step(coast)
        idle += r
    assert ret > 0 > idle


def test_observation_carries_only_pixels_and_commands_target_own_port():
    env = _env(player=2)
    obs, _ = env.reset(seed=0)
    assert isinstance(obs, np.ndarray) and obs.shape == (2, 72, 96)
    _, _, _, _, info = env.step(0)
    assert env.link.commands[-1].player == 2
    assert "reward_terms" in info


def test_requires_start_state():
    with pytest.raises(ValueError):
        MarioKart64Env(FakeLink(), FakeProgress(), MarioKart64(), EnvConfig())
