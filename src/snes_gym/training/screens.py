"""Quadros dos emuladores do treino em memória compartilhada, para a live mostrar todos jogando a 60 fps.

O treino escreve o último quadro de cada emulador; a live só lê. Um contador ímpar marca escrita em andamento
(seqlock): o leitor copia e confere se o contador ficou igual, sem trava entre processos."""

from __future__ import annotations

import struct
import time
from multiprocessing import shared_memory

import cv2
import numpy as np

MAGIC = b"SGT1"
HEADER = struct.Struct("<4sIIIQd")
HEADER_SIZE = 64
STALE_S = 2.0
MIN_SLOTS = 16


def share_name(game_id: str) -> str:
    return f"snesgym-{game_id}-treino"


class ScreenWriter:
    def __init__(self, game_id: str, max_hz: float = 120.0) -> None:
        self.name = share_name(game_id)
        self.interval = 1.0 / max_hz
        self._shm: shared_memory.SharedMemory | None = None
        self._shape: tuple[int, int, int] | None = None
        self._seq = 0
        self._last = 0.0
        self.disabled = False

    def write(self, frames: list[np.ndarray]) -> bool:
        now = time.perf_counter()
        if self.disabled or not frames or now - self._last < self.interval:
            return False
        self._last = now
        if self._shm is None and not self._open(frames):
            return False
        assert self._shm is not None and self._shape is not None
        h, w, _ = self._shape
        body = np.ndarray((len(frames), h, w, 3), np.uint8, self._shm.buf, offset=HEADER_SIZE)
        self._header(self._seq + 1, len(frames))
        for i, frame in enumerate(frames[: body.shape[0]]):
            body[i] = frame if frame.shape == self._shape else cv2.resize(frame, (w, h))
        self._header(self._seq + 1, len(frames))
        return True

    def _open(self, frames: list[np.ndarray]) -> bool:
        h, w = frames[0].shape[:2]
        self._shape = (h, w, 3)
        size = HEADER_SIZE + max(len(frames), MIN_SLOTS) * h * w * 3
        try:
            self._shm = shared_memory.SharedMemory(name=self.name, create=True, size=size)
        except FileExistsError:
            self._shm = self._take_over(HEADER_SIZE + len(frames) * h * w * 3)
            if self._shm is None:
                self.disabled = True
                return False
        return True

    def _take_over(self, needed: int) -> shared_memory.SharedMemory | None:
        """No Windows a memória de um treino que acabou vive enquanto a live a lê: parada e grande o bastante, serve."""
        try:
            shm = shared_memory.SharedMemory(name=self.name, create=False)
        except FileNotFoundError:
            return None
        stamp = HEADER.unpack_from(shm.buf, 0)[5]
        if shm.size < needed or time.time() - stamp <= STALE_S:
            shm.close()
            return None
        self._seq = HEADER.unpack_from(shm.buf, 0)[4] + (HEADER.unpack_from(shm.buf, 0)[4] % 2)
        return shm

    def _header(self, seq: int, count: int) -> None:
        assert self._shm is not None and self._shape is not None
        self._seq = seq
        h, w, _ = self._shape
        HEADER.pack_into(self._shm.buf, 0, MAGIC, count, h, w, seq, time.time())

    def close(self) -> None:
        if self._shm is not None:
            self._shm.close()
            self._shm.unlink()
            self._shm = None


class ScreenReader:
    """Lê os quadros do treino em curso; sem treino (ou com o treino parado) devolve None."""

    def __init__(self, game_id: str) -> None:
        self.name = share_name(game_id)
        self._shm: shared_memory.SharedMemory | None = None
        self._next_try = 0.0

    def read(self, after: int = -1) -> tuple[int, np.ndarray] | None:
        """Quadros mais novos que `after`; None sem treino ou sem quadro novo."""
        shm = self._attach()
        if shm is None:
            return None
        for _ in range(4):
            magic, count, h, w, seq, stamp = HEADER.unpack_from(shm.buf, 0)
            if magic != MAGIC or time.time() - stamp > STALE_S:
                self.close()
                return None
            if seq == after:
                return None
            if seq % 2 or min(count, h, w) <= 0 or HEADER_SIZE + count * h * w * 3 > shm.size:
                time.sleep(0.0005)
                continue
            frames = np.ndarray((count, h, w, 3), np.uint8, shm.buf, offset=HEADER_SIZE).copy()
            if HEADER.unpack_from(shm.buf, 0)[4] == seq:
                return seq, frames
        return None

    def _attach(self) -> shared_memory.SharedMemory | None:
        if self._shm is not None:
            return self._shm
        now = time.monotonic()
        if now < self._next_try:
            return None
        self._next_try = now + 1.0
        try:
            self._shm = shared_memory.SharedMemory(name=self.name, create=False)
        except FileNotFoundError:
            return None
        return self._shm

    def close(self) -> None:
        if self._shm is not None:
            self._shm.close()
            self._shm = None
            self._next_try = time.monotonic() + 1.0


def strip(frames: np.ndarray, tile: tuple[int, int], gap: int) -> np.ndarray:
    """Faixa RGB com um quadro por emulador e vão preto entre eles; o overlay recorta os cantos e o vão."""
    tw, th = tile
    count = frames.shape[0]
    out = np.zeros((th, count * tw + (count - 1) * gap, 3), np.uint8)
    for i, frame in enumerate(frames):
        x = i * (tw + gap)
        out[:, x : x + tw] = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)
    return out


def grid(frames: np.ndarray, cols: int, gap: int) -> np.ndarray:
    """Grade RGB com os quadros no tamanho original, `cols` por linha, vão preto entre eles."""
    count, th, tw = frames.shape[:3]
    cols = max(1, min(cols, count))
    rows = -(-count // cols)
    out = np.zeros((rows * th + (rows - 1) * gap, cols * tw + (cols - 1) * gap, 3), np.uint8)
    for i, frame in enumerate(frames):
        y, x = (i // cols) * (th + gap), (i % cols) * (tw + gap)
        out[y : y + th, x : x + tw] = frame
    return out
