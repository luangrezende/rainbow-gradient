from __future__ import annotations

from collections import deque

import cv2
import numpy as np

from snes_gym.game import Perception, Rect


def crop(frame: np.ndarray, viewport: Rect) -> np.ndarray:
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = viewport.to_pixels(w, h)
    return frame[y0:y1, x0:x1]


def preprocess(frame: np.ndarray, viewport: Rect, cfg: Perception) -> np.ndarray:
    """RGB (H, W, 3) -> (C, h, w) uint8 só com os pixels da viewport."""
    small = cv2.resize(crop(frame, viewport), (cfg.width, cfg.height), interpolation=cv2.INTER_AREA)
    if cfg.grayscale:
        return cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)[np.newaxis]
    return np.ascontiguousarray(small.transpose(2, 0, 1))


class FrameStack:
    def __init__(self, cfg: Perception) -> None:
        self.cfg = cfg
        self._frames: deque[np.ndarray] = deque(maxlen=cfg.stack)

    def reset(self, first: np.ndarray) -> np.ndarray:
        self._frames.clear()
        self._frames.extend([first] * self.cfg.stack)
        return self.observation()

    def push(self, frame: np.ndarray) -> np.ndarray:
        if not self._frames:
            return self.reset(frame)
        self._frames.append(frame)
        return self.observation()

    def observation(self) -> np.ndarray:
        return np.concatenate(list(self._frames), axis=0)
