import dataclasses

import gymnasium as gym
import numpy as np
import pytest

from rainbow_gradient.learning.evolution import EvolutionConfig, Evolver, MlpPolicy, PoolingEncoder, evaluate


def _policy(rng):
    return MlpPolicy((4, 8, 2), rng=rng)


def test_vector_roundtrip_changes_behaviour():
    rng = np.random.default_rng(0)
    pol = _policy(rng)
    v = pol.get_vector()
    pol.set_vector(np.zeros_like(v))
    assert np.allclose(pol.logits(np.ones(4)), 0)
    pol.set_vector(v)
    assert np.allclose(pol.get_vector(), v)
    with pytest.raises(ValueError):
        pol.set_vector(np.zeros(3))


def test_pooling_encoder_is_frozen_and_normalized():
    enc = PoolingEncoder(block=4)
    out = enc(np.full((2, 8, 8), 255, np.uint8))
    assert out.shape == (8,) and np.allclose(out, 1.0)


@pytest.mark.parametrize("method", ["genetic", "es"])
def test_evolution_learns_cartpole_beyond_random_baseline(method):
    env = gym.make("CartPole-v1")
    cfg = EvolutionConfig(
        method=method,
        population=20,
        generations=10,
        episodes_per_eval=2,
        max_steps=500,
        seed=7,
        elite=4,
        newcomers=2,
        es_mu=5,
    )
    evolver = Evolver(cfg, _policy)
    state = evolver.run(env)

    rng = np.random.default_rng(123)
    baseline = np.mean(
        [evaluate(_policy(rng), _policy(rng).get_vector(), env, [1, 2, 3], 500) for _ in range(10)]
    )
    champion = evaluate(evolver.policy, state.champion, env, [11, 12, 13, 14, 15], 500)
    env.close()
    assert champion > 3 * baseline
    assert state.history[-1].best >= state.history[0].best


def test_checkpoint_resume_continues_same_trajectory(tmp_path):
    env = gym.make("CartPole-v1")
    cfg = EvolutionConfig(
        population=10,
        generations=4,
        episodes_per_eval=1,
        max_steps=100,
        seed=1,
        elite=3,
        newcomers=1,
        es_mu=3,
    )
    full = Evolver(cfg, _policy)
    full.run(env)

    half_cfg = dataclasses.replace(cfg, generations=2)
    first = Evolver(half_cfg, _policy)
    ck = tmp_path / "evo.npz"
    first.run(env, checkpoint=ck)
    resumed = Evolver(cfg, _policy)
    resumed.load(ck)
    resumed.run(env)
    env.close()
    assert [h.best for h in resumed.state.history] == [h.best for h in full.state.history]
    assert np.allclose(resumed.state.champion, full.state.champion)
