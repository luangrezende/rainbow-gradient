"""Telemetria do treino e da prévia da policy, em arquivos que o desktop lê (versão 1).

Na pasta do run:
- meta.json: rótulos das ações, baselines medidas, orçamento;
- live.json: último passo amostrado (o que a rede vê, probabilidades, ação, valor, recompensa por termo), trocado
  de forma atômica algumas vezes por segundo;
- episodes.jsonl: uma linha por episódio terminado;
- updates.jsonl: uma linha por atualização do PPO (entropia, perdas, KL).
Um arquivo `stop` na pasta pede para o treino parar e salvar.
"""

from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
from stable_baselines3.common.callbacks import BaseCallback

TELEMETRY_VERSION = 1


def net_input_png(obs: np.ndarray) -> str:
    """(C, H, W) uint8 -> quadros lado a lado, do mais antigo ao atual, em PNG base64."""
    tiles = np.concatenate(list(obs), axis=1) if obs.ndim == 3 else obs
    ok, buf = cv2.imencode(".png", np.ascontiguousarray(tiles))
    if not ok:
        raise RuntimeError("falha ao codificar PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def write_atomic(path: Path, payload: dict[str, Any], attempts: int = 10) -> None:
    """Troca o arquivo inteiro de uma vez. No Windows a troca falha enquanto outro processo (o app) lê o destino,
    então tenta de novo por um instante antes de desistir."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.01 * (attempt + 1))


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


@torch.inference_mode()
def policy_view(model: Any, obs: np.ndarray) -> tuple[list[float], float]:
    """Probabilidades de cada ação e valor estimado para uma observação, pela própria policy."""
    tensor, _ = model.policy.obs_to_tensor(obs)
    dist = model.policy.get_distribution(tensor)
    probs = dist.distribution.probs[0].detach().cpu().numpy().astype(float).tolist()
    value = float(model.policy.predict_values(tensor)[0].item())
    return probs, value


def decision_snapshot(
    game: Any,
    action: int,
    probs: list[float],
    value: float,
    info: dict[str, Any],
    episode_terms: dict[str, float],
    episode: int,
    step: int,
) -> dict[str, Any]:
    labels = [a.label() for a in game.actions]
    pressed = [b for b, on in game.decode_action(action, 1).buttons.items() if on]
    return {
        "episode": episode,
        "step": step,
        "action": action,
        "action_label": labels[action],
        "buttons": pressed,
        "probs": [{"label": lbl, "p": round(p, 4)} for lbl, p in zip(labels, probs, strict=True)],
        "value": round(value, 3),
        "reward_terms": {k: round(v, 4) for k, v in info.get("reward_terms", {}).items()},
        "episode_terms": {k: round(v, 3) for k, v in episode_terms.items()},
        "checkpoints": round(float(info.get("best_progress", 0.0)) * 30, 2),
        "laps": int(info.get("laps", 0)),
        "flags": list(info.get("flags", [])),
        "emu_frame": int(info.get("emu_frame", 0)),
    }


class TelemetryCallback(BaseCallback):
    def __init__(self, run_dir: Path, game: Any, hz: float = 6.0, deadline: float | None = None) -> None:
        super().__init__()
        self.run_dir, self.game, self.interval, self.deadline = run_dir, game, 1.0 / hz, deadline
        self.episode = 0
        self.step_in_episode = 0
        self.terms: dict[str, float] = {}
        self._last = 0.0
        self._t0 = time.perf_counter()
        self._steps0 = 0
        self.telemetry_errors = 0
        self.last_telemetry_error = ""

    def _safe(self, write: Any, path: Path, payload: dict[str, Any]) -> None:
        """Falha de telemetria (arquivo preso pelo leitor, disco) é contada e vai para o relatório; o treino segue."""
        try:
            write(path, payload)
        except OSError as exc:
            self.telemetry_errors += 1
            self.last_telemetry_error = f"{type(exc).__name__}: {exc}"

    def _on_training_start(self) -> None:
        self._steps0 = self.model.num_timesteps
        self.episode = (
            sum(1 for _ in (self.run_dir / "episodes.jsonl").open(encoding="utf-8"))
            if (self.run_dir / "episodes.jsonl").is_file()
            else 0
        )

    def _on_step(self) -> bool:
        info = self.locals["infos"][0]
        action = int(np.asarray(self.locals["actions"]).reshape(-1)[0])
        self.step_in_episode += 1
        for k, v in info.get("reward_terms", {}).items():
            self.terms[k] = self.terms.get(k, 0.0) + float(v)
        now = time.perf_counter()
        if now - self._last >= self.interval:
            self._last = now
            obs = self.locals["obs_tensor"][0].detach().cpu().numpy().astype(np.uint8)
            probs, value = policy_view(self.model, obs)
            snap = decision_snapshot(
                self.game, action, probs, value, info, self.terms, self.episode, self.step_in_episode
            )
            elapsed = max(now - self._t0, 1e-9)
            self._safe(
                write_atomic,
                self.run_dir / "live.json",
                {
                    "v": TELEMETRY_VERSION,
                    "kind": "train",
                    "t": time.time(),
                    "timesteps": int(self.model.num_timesteps),
                    "steps_per_s": round((self.model.num_timesteps - self._steps0) / elapsed, 1),
                    "net_shape": list(obs.shape),
                    "net_png": net_input_png(obs),
                    **snap,
                },
            )
        if "episode" in info:
            self._safe(
                append_jsonl,
                self.run_dir / "episodes.jsonl",
                {
                    "v": TELEMETRY_VERSION,
                    "episode": self.episode,
                    "t": time.time(),
                    "timesteps": int(self.model.num_timesteps),
                    "reward": round(float(info["episode"]["r"]), 3),
                    "steps": int(info["episode"]["l"]),
                    "checkpoints": round(float(info.get("best_progress", 0)) * 30, 2),
                    "laps": int(info.get("laps", 0)),
                    "outcome": info.get("outcome", ""),
                    "terms": {k: round(v, 3) for k, v in self.terms.items()},
                },
            )
            self.episode += 1
            self.step_in_episode = 0
            self.terms = {}
        if (self.run_dir / "stop").exists():
            return False
        return self.deadline is None or time.monotonic() < self.deadline

    def _on_rollout_end(self) -> None:
        values = {
            k.split("/", 1)[1]: float(v)
            for k, v in self.model.logger.name_to_value.items()
            if k.startswith("train/")
        }
        if values:
            self._safe(
                append_jsonl,
                self.run_dir / "updates.jsonl",
                {
                    "v": TELEMETRY_VERSION,
                    "t": time.time(),
                    "timesteps": int(self.model.num_timesteps),
                    **values,
                },
            )
