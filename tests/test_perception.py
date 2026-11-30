import numpy as np
import pytest

from rainbow_gradient.core.contracts import Rect
from rainbow_gradient.perception.pipeline import FrameStack, PerceptionConfig, preprocess


def _split_screen(h=240, w=320):
    frame = np.zeros((h, w, 3), np.uint8)
    frame[: h // 2] = (255, 0, 0)  # P1 em cima, vermelho
    frame[h // 2 :] = (0, 255, 0)  # P2 embaixo, verde
    return frame


def test_p2_crop_contains_no_p1_pixels():
    obs = preprocess(_split_screen(), Rect(0, 0.5, 1, 1), PerceptionConfig(grayscale=False, stack=1))
    assert obs.shape == (3, 72, 96)
    assert obs[0].max() == 0 and obs[1].min() == 255


def test_grayscale_shape_and_dtype():
    obs = preprocess(_split_screen(), Rect(0, 0, 1, 1), PerceptionConfig(width=84, height=84))
    assert obs.shape == (1, 84, 84) and obs.dtype == np.uint8


def test_frame_stack_keeps_order_and_fills_on_reset():
    cfg = PerceptionConfig(stack=3, width=16, height=16)
    stack = FrameStack(cfg)
    frames = [np.full((1, 16, 16), v, np.uint8) for v in (1, 2, 3, 4)]
    assert stack.reset(frames[0])[:, 0, 0].tolist() == [1, 1, 1]
    for f in frames[1:]:
        out = stack.push(f)
    assert out[:, 0, 0].tolist() == [2, 3, 4]
    assert out.shape == cfg.shape


def test_rejects_untested_resolution():
    with pytest.raises(ValueError):
        PerceptionConfig(width=8)
