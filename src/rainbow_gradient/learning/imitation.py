"""Behavior Cloning (Imitation Mode): CNN pequena aprende a ação humana a partir dos pixels do próprio jogador.

Acurácia offline não prova que a rede dirige; a prova é a avaliação closed-loop no emulador.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import torch
from torch import nn

from rainbow_gradient.bridge.protocol import decode_buttons
from rainbow_gradient.core.contracts import ControllerCommand, Rect
from rainbow_gradient.datasets.demonstrations import DemonstrationStore
from rainbow_gradient.games.mk64.actions import KartAction, nearest_action
from rainbow_gradient.perception.pipeline import FrameStack, PerceptionConfig, preprocess


class KartCnn(nn.Module):
    """Mesma topologia do NatureCNN do SB3 (features 512), para a transferência BC → PPO ser comparável."""

    def __init__(self, channels: int, height: int, width: int, n_actions: int, features: int = 512) -> None:
        super().__init__()
        self.cnn = nn.Sequential(
            nn.Conv2d(channels, 32, 8, stride=4),
            nn.ReLU(),
            nn.Conv2d(32, 64, 4, stride=2),
            nn.ReLU(),
            nn.Conv2d(64, 64, 3, stride=1),
            nn.ReLU(),
            nn.Flatten(),
        )
        with torch.no_grad():
            n_flat = self.cnn(torch.zeros(1, channels, height, width)).shape[1]
        self.linear = nn.Sequential(nn.Linear(n_flat, features), nn.ReLU())
        self.head = nn.Linear(features, n_actions)

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        x = obs.float() / 255.0
        return self.head(self.linear(self.cnn(x)))


@dataclass(slots=True)
class BcConfig:
    epochs: int = 10
    batch_size: int = 128
    lr: float = 3e-4
    weight_decay: float = 1e-5
    seed: int = 0
    device: str = "auto"
    balance_classes: bool = True


@dataclass(slots=True)
class BcReport:
    epochs: list[dict[str, float]] = field(default_factory=list)
    per_action_recall: dict[str, float] = field(default_factory=dict)
    train_samples: int = 0
    val_samples: int = 0
    device: str = ""
    seconds: float = 0.0


def resolve_device(name: str) -> torch.device:
    if name == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(name)


def build_dataset(
    store: DemonstrationStore,
    session_ids: list[str],
    viewport: Rect,
    perception: PerceptionConfig,
    actions: tuple[KartAction, ...],
    max_steer: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Empilha frames por sessão (nunca cruza sessões) e rotula com a ação humana do mesmo frame."""
    obs_list: list[np.ndarray] = []
    labels: list[int] = []
    for sid in session_ids:
        meta = next(s for s in store.sessions() if s["id"] == sid)["meta"]
        port = int(meta["player"])
        stack = FrameStack(perception)
        first = True
        for chunk in store.load(sid):
            for frame, mask, x, y in zip(chunk["frames"], chunk["mask"], chunk["x"], chunk["y"], strict=True):
                small = preprocess(frame, viewport, perception)
                obs = stack.reset(small) if first else stack.push(small)
                first = False
                human = ControllerCommand(
                    port, decode_buttons(int(mask)), {"X Axis": int(x), "Y Axis": int(y)}
                )
                obs_list.append(obs)
                labels.append(nearest_action(actions, human, max_steer))
    if not obs_list:
        return np.zeros((0, *perception.shape), np.uint8), np.zeros(0, np.int64)
    return np.stack(obs_list), np.asarray(labels, np.int64)


def train_bc(
    model: KartCnn,
    train: tuple[np.ndarray, np.ndarray],
    val: tuple[np.ndarray, np.ndarray],
    n_actions: int,
    cfg: BcConfig,
    action_labels: list[str] | None = None,
) -> BcReport:
    torch.manual_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)
    device = resolve_device(cfg.device)
    model.to(device)
    x_tr, y_tr = train
    x_va, y_va = val
    if len(x_tr) == 0:
        raise ValueError("dataset de treino vazio")
    weight = None
    if cfg.balance_classes:
        counts = np.bincount(y_tr, minlength=n_actions).astype(np.float32)
        w = np.where(counts > 0, counts.sum() / np.maximum(counts, 1) / n_actions, 0.0)
        weight = torch.tensor(w, dtype=torch.float32, device=device)
    loss_fn = nn.CrossEntropyLoss(weight=weight)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    report = BcReport(train_samples=len(x_tr), val_samples=len(x_va), device=str(device))
    start = time.perf_counter()
    for epoch in range(cfg.epochs):
        model.train()
        order = rng.permutation(len(x_tr))
        total, n = 0.0, 0
        for i in range(0, len(order), cfg.batch_size):
            idx = order[i : i + cfg.batch_size]
            xb = torch.from_numpy(x_tr[idx]).to(device)
            yb = torch.from_numpy(y_tr[idx]).to(device)
            loss = loss_fn(model(xb), yb)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
            n += len(idx)
        row = {"epoch": float(epoch), "train_loss": total / n}
        if len(x_va):
            acc, recall = evaluate_bc(model, x_va, y_va, n_actions, device)
            row["val_accuracy"] = acc
            names = action_labels or [str(i) for i in range(n_actions)]
            report.per_action_recall = {names[k]: v for k, v in recall.items()}
        report.epochs.append(row)
    report.seconds = time.perf_counter() - start
    return report


@torch.inference_mode()
def evaluate_bc(
    model: KartCnn, x: np.ndarray, y: np.ndarray, n_actions: int, device: torch.device, batch: int = 512
) -> tuple[float, dict[int, float]]:
    model.eval()
    preds = []
    for i in range(0, len(x), batch):
        preds.append(model(torch.from_numpy(x[i : i + batch]).to(device)).argmax(1).cpu().numpy())
    p = np.concatenate(preds)
    recall = {k: float((p[y == k] == k).mean()) for k in range(n_actions) if (y == k).any()}
    return float((p == y).mean()), recall


def save_bc(
    path: Path,
    model: KartCnn,
    cfg: BcConfig,
    perception: PerceptionConfig,
    action_labels: list[str],
    report: BcReport,
    provenance: dict[str, object],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "format": 1,
            "state_dict": model.state_dict(),
            "bc_config": asdict(cfg),
            "perception": asdict(perception),
            "actions": action_labels,
            "report": asdict(report),
            "provenance": provenance,
            "torch": torch.__version__,
        },
        path,
    )
    path.with_suffix(".json").write_text(
        json.dumps({k: v for k, v in asdict(report).items()}, indent=2), encoding="utf-8"
    )
