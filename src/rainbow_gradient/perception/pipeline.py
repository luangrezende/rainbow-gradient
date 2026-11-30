from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from rainbow_gradient.core.contracts import Rect


@dataclass(frozen=True, slots=True)
class PerceptionConfig:
    width: int = 96
    height: int = 72
    grayscale: bool = True
    stack: int = 4

    def __post_init__(self) -> None:
        if not (16 <= self.width <= 320 and 16 <= self.height <= 240):
            raise ValueError("resolução de entrada fora do intervalo testado")
        if not 1 <= self.stack <= 16:
            raise ValueError("stack entre 1 e 16")

    @property
    def channels(self) -> int:
        return self.stack * (1 if self.grayscale else 3)

    @property
    def shape(self) -> tuple[int, int, int]:
        """Formato CHW que a policy recebe (canais = stack x cor)."""
        return (self.channels, self.height, self.width)


def crop(frame: np.ndarray, viewport: Rect) -> np.ndarray:
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = viewport.to_pixels(w, h)
    return frame[y0:y1, x0:x1]


def preprocess(frame: np.ndarray, viewport: Rect, cfg: PerceptionConfig) -> np.ndarray:
    """RGB (H, W, 3) -> (C, h, w) uint8 só com os pixels da viewport do jogador."""
    region = crop(frame, viewport)
    small = cv2.resize(region, (cfg.width, cfg.height), interpolation=cv2.INTER_AREA)
    if cfg.grayscale:
        return cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)[np.newaxis]
    return np.ascontiguousarray(small.transpose(2, 0, 1))


class FrameStack:
    def __init__(self, cfg: PerceptionConfig) -> None:
        self.cfg = cfg
        self._frames: deque[np.ndarray] = deque(maxlen=cfg.stack)

    def reset(self, first: np.ndarray) -> np.ndarray:
        self._frames.clear()
        for _ in range(self.cfg.stack):
            self._frames.append(first)
        return self.observation()

    def push(self, frame: np.ndarray) -> np.ndarray:
        if not self._frames:
            return self.reset(frame)
        self._frames.append(frame)
        return self.observation()

    def observation(self) -> np.ndarray:
        return np.concatenate(list(self._frames), axis=0)
