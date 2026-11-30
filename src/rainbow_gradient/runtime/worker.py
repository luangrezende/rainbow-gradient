"""Canal dos workers que o desktop abre: uma mensagem JSON por linha no stdout, "stop" ou fim do stdin para parar.

Contrato lido por `PreviewSession` no desktop; mudar um campo exige subir `PROTOCOL_VERSION` nos dois lados.
"""

from __future__ import annotations

import base64
import json
import statistics
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, TextIO

import cv2
import numpy as np

PROTOCOL_VERSION = 1


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def png_b64(image: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("falha ao codificar PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def rgb_png_b64(pixels: np.ndarray) -> str:
    return png_b64(cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR))


def net_input_png(obs: np.ndarray) -> str:
    """(C, H, W) uint8 -> quadros lado a lado, do mais antigo ao atual, em PNG base64."""
    tiles = np.concatenate(list(obs), axis=1) if obs.ndim == 3 else obs
    return png_b64(np.ascontiguousarray(tiles))


class WorkerChannel:
    def __init__(self, out: TextIO | None = None, inp: TextIO | None = None) -> None:
        self._out = out or sys.stdout
        self._in = inp or sys.stdin
        self.stop = threading.Event()

    def emit(self, payload: dict[str, Any]) -> None:
        self._out.write(json.dumps({"v": PROTOCOL_VERSION, **payload}, ensure_ascii=False) + "\n")
        self._out.flush()

    def error(self, message: str) -> None:
        self.emit({"type": "error", "message": message})

    def listen_for_stop(self) -> None:
        threading.Thread(target=self._watch_input, daemon=True).start()

    def _watch_input(self) -> None:
        for line in self._in:
            if line.strip() == "stop":
                break
        self.stop.set()


class Throttle:
    """Limita a taxa de mensagens de frame; o laço do emulador segue na velocidade dele."""

    def __init__(self, fps: int, clock: Callable[[], float] = time.perf_counter) -> None:
        self._interval = 1.0 / max(1, fps)
        self._clock = clock
        self._last = float("-inf")

    def ready(self, force: bool = False) -> bool:
        now = self._clock()
        if not force and now - self._last < self._interval:
            return False
        self._last = now
        return True


class RttWindow:
    """p50/p95 da latência dos últimos passos (ida e volta de um STEP, com o frame)."""

    def __init__(self, size: int = 120) -> None:
        self._values: deque[float] = deque(maxlen=size)

    def add(self, rtt_ms: float) -> None:
        self._values.append(rtt_ms)

    def summary(self) -> tuple[float, float]:
        if not self._values:
            return 0.0, 0.0
        values = list(self._values)
        return statistics.median(values), percentile(values, 0.95)
