"""PPO (Reinforcement Mode) com Stable-Baselines3 sobre o ambiente Gymnasium do jogo."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import gymnasium as gym
import torch
from stable_baselines3 import PPO

from rainbow_gradient.learning.imitation import KartCnn, resolve_device


@dataclass(slots=True)
class PpoConfig:
    n_steps: int = 512
    batch_size: int = 128
    n_epochs: int = 4
    learning_rate: float = 2.5e-4
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_range: float = 0.1
    ent_coef: float = 0.01
    target_kl: float | None = None
    seed: int = 0
    device: str = "auto"


def make_ppo(env: gym.Env[Any, Any], cfg: PpoConfig, tensorboard_log: str | None = None) -> PPO:
    return PPO(
        "CnnPolicy",
        env,
        n_steps=cfg.n_steps,
        batch_size=cfg.batch_size,
        n_epochs=cfg.n_epochs,
        learning_rate=cfg.learning_rate,
        gamma=cfg.gamma,
        gae_lambda=cfg.gae_lambda,
        clip_range=cfg.clip_range,
        ent_coef=cfg.ent_coef,
        target_kl=cfg.target_kl,
        seed=cfg.seed,
        device=str(resolve_device(cfg.device)),
        tensorboard_log=tensorboard_log,
        verbose=0,
    )


def transfer_bc_encoder(bc: KartCnn, model: PPO) -> list[str]:
    """Copia a CNN do BC para o extrator do PPO quando as formas batem; devolve os tensores copiados.

    Só nomes não bastam: cada tensor é conferido por forma, e a lista vazia significa transferência recusada.
    """
    target = model.policy.features_extractor
    src = {f"cnn.{k}": v for k, v in bc.cnn.state_dict().items()}
    src |= {f"linear.{k}": v for k, v in bc.linear.state_dict().items()}
    dst = target.state_dict()
    if set(src) != set(dst) or any(src[k].shape != dst[k].shape for k in dst):
        return []
    with torch.no_grad():
        target.load_state_dict(src)
    if not model.policy.share_features_extractor:
        model.policy.vf_features_extractor.load_state_dict(src)
    return sorted(src)


def save_for_resume(model: PPO, path: Path, cfg: PpoConfig) -> None:
    """Checkpoint de retomada: pesos, otimizador e contador de passos (o SB3 guarda tudo no zip)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    model.save(path)
    path.with_suffix(".config.txt").write_text(repr(asdict(cfg)), encoding="utf-8")
