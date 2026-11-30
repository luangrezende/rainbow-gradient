"""PPO contra o emulador falso: prova o caminho de treino, checkpoint e transferência BC → PPO."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402

from rainbow_gradient.learning.imitation import KartCnn  # noqa: E402
from rainbow_gradient.learning.ppo import PpoConfig, make_ppo, save_for_resume, transfer_bc_encoder  # noqa: E402

from .test_env import _env  # noqa: E402

CFG = PpoConfig(n_steps=64, batch_size=32, n_epochs=1, device="cpu")


def _params(model):
    return [p.detach().clone() for p in model.policy.parameters()]


def test_smoke_training_updates_policy_and_resumes_step_counter(tmp_path):
    env = _env(max_steps=100)
    model = make_ppo(env, CFG)
    before = _params(model)
    model.learn(total_timesteps=128)
    after = _params(model)
    assert any(not torch.equal(a, b) for a, b in zip(before, after, strict=True))

    ck = tmp_path / "ppo.zip"
    save_for_resume(model, ck, CFG)
    resumed = PPO.load(ck, env=_env(max_steps=100), device="cpu")
    assert resumed.num_timesteps == model.num_timesteps
    resumed.learn(total_timesteps=64, reset_num_timesteps=False)
    assert resumed.num_timesteps > model.num_timesteps


def test_bc_encoder_transfers_by_shape_into_ppo():
    env = _env(max_steps=50)
    model = make_ppo(env, CFG)
    c, h, w = env.observation_space.shape
    bc = KartCnn(c, h, w, n_actions=env.action_space.n)
    copied = transfer_bc_encoder(bc, model)
    assert copied
    got = model.policy.features_extractor.state_dict()
    assert all(
        torch.equal(got[k], v)
        for k, v in {
            **{f"cnn.{k}": v for k, v in bc.cnn.state_dict().items()},
            **{f"linear.{k}": v for k, v in bc.linear.state_dict().items()},
        }.items()
    )


def test_transfer_refuses_mismatched_shapes():
    env = _env(max_steps=50)
    model = make_ppo(env, CFG)
    bc = KartCnn(1, 84, 84, n_actions=3)
    assert transfer_bc_encoder(bc, model) == []


def test_policy_inference_is_deterministic_in_eval():
    env = _env(max_steps=50)
    model = make_ppo(env, CFG)
    obs, _ = env.reset(seed=0)
    a1, _ = model.predict(obs, deterministic=True)
    a2, _ = model.predict(obs, deterministic=True)
    assert int(a1) == int(a2) and 0 <= int(a1) < env.action_space.n
    assert isinstance(obs, np.ndarray)
