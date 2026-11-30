import base64
import sys
import threading

import cv2
import numpy as np
import pytest

pytest.importorskip("stable_baselines3")

from rainbow_gradient.games.smk.adapter import SuperMarioKart  # noqa: E402
from rainbow_gradient.runtime.worker import net_input_png  # noqa: E402
from rainbow_gradient.training.telemetry import decision_snapshot, write_atomic  # noqa: E402


def test_net_input_png_tiles_frames_oldest_to_newest():
    obs = np.stack([np.full((4, 6), v, np.uint8) for v in (10, 20, 30, 40)])
    img = cv2.imdecode(np.frombuffer(base64.b64decode(net_input_png(obs)), np.uint8), cv2.IMREAD_GRAYSCALE)
    assert img.shape == (4, 24)
    assert [int(img[0, i * 6]) for i in range(4)] == [10, 20, 30, 40]


def test_decision_snapshot_lists_pressed_buttons_probabilities_and_reward_terms():
    game = SuperMarioKart()
    probs = [0.0] * game.action_count
    probs[0] = 1.0
    info = {
        "reward_terms": {"progress": 0.5, "time": -0.01},
        "best_progress": 0.2,
        "laps": 0,
        "flags": ["reverse"],
    }
    snap = decision_snapshot(game, 0, probs, 3.2, info, {"progress": 4.0}, episode=7, step=12)
    assert set(snap["buttons"]) == {"Left", "B"}
    assert snap["action_label"] == game.actions[0].label()
    assert len(snap["probs"]) == game.action_count and snap["probs"][0]["p"] == 1.0
    assert snap["checkpoints"] == pytest.approx(6.0)
    assert snap["reward_terms"]["time"] == -0.01 and snap["flags"] == ["reverse"]


@pytest.mark.skipif(sys.platform != "win32", reason="trava de arquivo do Windows")
def test_write_atomic_survives_reader_holding_the_file_briefly(tmp_path):
    target = tmp_path / "live.json"
    target.write_text("{}", encoding="utf-8")
    reader = target.open("rb")  # handle sem FILE_SHARE_DELETE: o os.replace falha enquanto ele existe
    threading.Timer(0.05, reader.close).start()
    write_atomic(target, {"ok": True})
    assert target.read_text(encoding="utf-8") == '{"ok": true}'


def test_callback_write_failure_is_counted_not_raised(tmp_path):
    from rainbow_gradient.training.telemetry import TelemetryCallback

    cb = TelemetryCallback(tmp_path, SuperMarioKart())

    def boom(path, payload):
        raise PermissionError("preso")

    cb._safe(boom, tmp_path / "x.json", {})
    assert cb.telemetry_errors == 1 and "PermissionError" in cb.last_telemetry_error


def test_write_atomic_replaces_whole_file(tmp_path):
    target = tmp_path / "live.json"
    write_atomic(target, {"a": 1})
    write_atomic(target, {"b": 2})
    assert target.read_text(encoding="utf-8") == '{"b": 2}'
    assert not (tmp_path / "live.tmp").exists()
