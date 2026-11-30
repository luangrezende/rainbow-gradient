"""BC com dados sintéticos: prova treino e atualização de pesos, não que a rede dirige no MK64."""

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from rainbow_gradient.core.contracts import FULL_FRAME  # noqa: E402
from rainbow_gradient.datasets.demonstrations import DemonstrationStore, SessionMeta  # noqa: E402
from rainbow_gradient.games.mk64.adapter import MarioKart64  # noqa: E402
from rainbow_gradient.learning.imitation import BcConfig, KartCnn, build_dataset, train_bc  # noqa: E402
from rainbow_gradient.perception.pipeline import PerceptionConfig  # noqa: E402

PERC = PerceptionConfig(width=48, height=48, stack=2)


def _synthetic(n, rng):
    """Imagem clara → ação 0, escura → ação 1: aprendível só olhando os pixels."""
    y = rng.integers(0, 2, n)
    x = np.where(y[:, None, None, None] == 0, 200, 40).astype(np.uint8)
    x = np.broadcast_to(x, (n, *PERC.shape)).copy()
    x += rng.integers(0, 30, x.shape, dtype=np.uint8)
    return x, y.astype(np.int64)


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
def test_bc_learns_pixel_rule_and_updates_weights(seed):
    rng = np.random.default_rng(seed)
    torch.manual_seed(seed)
    model = KartCnn(*PERC.shape, n_actions=2)
    before = [p.detach().clone() for p in model.parameters()]
    report = train_bc(
        model, _synthetic(512, rng), _synthetic(128, rng), 2, BcConfig(epochs=3, batch_size=64, device="cpu")
    )
    changed = sum(not torch.equal(a, b.cpu()) for a, b in zip(before, model.parameters(), strict=True))
    assert changed == len(before)
    assert report.epochs[-1]["val_accuracy"] > 0.95
    assert report.epochs[-1]["train_loss"] < report.epochs[0]["train_loss"]


def test_dataset_labels_human_input_and_never_crosses_sessions(tmp_path):
    store = DemonstrationStore(tmp_path)
    meta = SessionMeta("x" * 40, "core", "mk64", "luigi", "time-trial", "mario", 1, (0, 0, 1, 1), (32, 32, 3))
    ids = []
    for brightness, steer in ((250, -127), (10, 127)):
        w = store.start(meta)
        for i in range(6):
            w.add(np.full((32, 32, 3), brightness, np.uint8), mask=1, x=steer, y=0, emu_frame=i, lagged=False)
        w.close()
        ids.append(w.id)
    game = MarioKart64()
    x, y = build_dataset(store, ids, FULL_FRAME, PERC, game.actions, 127)
    assert x.shape == (12, *PERC.shape)
    assert game.actions[y[0]].steer == -1.0 and game.actions[y[-1]].steer == 1.0
    assert x[6, 0].mean() < 50, "a pilha da 2ª sessão não pode conter frames da 1ª"


@pytest.mark.gpu
@pytest.mark.skipif(not torch.cuda.is_available(), reason="sem CUDA")
def test_bc_step_runs_on_cuda():
    rng = np.random.default_rng(1)
    model = KartCnn(*PERC.shape, n_actions=2)
    report = train_bc(
        model, _synthetic(64, rng), _synthetic(32, rng), 2, BcConfig(epochs=1, batch_size=32, device="cuda")
    )
    assert report.device.startswith("cuda")
