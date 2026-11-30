"""Demonstrações humanas: frame do jogador + input efetivo do mesmo controle, por frame.

Formato v1: um diretório por sessão com blocos ``chunk-NNNNN.npz`` (frames uint8 comprimidos, máscara de botões,
eixos, frame do emulador, lag) e um catálogo SQLite com a procedência. O rótulo é sempre o input do controle cujo
jogador aparece na imagem.
"""

from __future__ import annotations

import json
import random
import shutil
import sqlite3
import time
import uuid
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

DATASET_FORMAT = 1


@dataclass(frozen=True, slots=True)
class SessionMeta:
    rom_sha1: str
    core: str
    game: str
    track: str
    mode: str
    character: str
    player: int
    viewport: tuple[float, float, float, float]
    frame_shape: tuple[int, int, int]
    start_state: str = ""
    notes: str = ""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY, created REAL NOT NULL, format INTEGER NOT NULL, meta TEXT NOT NULL,
  frames INTEGER NOT NULL DEFAULT 0, chunks INTEGER NOT NULL DEFAULT 0, outcome TEXT NOT NULL DEFAULT 'recording'
);
"""


class DemonstrationStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(root / "catalog.sqlite")
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def start(self, meta: SessionMeta, chunk_frames: int = 512) -> DemonstrationWriter:
        sid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self._db.execute(
            "INSERT INTO sessions (id, created, format, meta) VALUES (?, ?, ?, ?)",
            (sid, time.time(), DATASET_FORMAT, json.dumps(asdict(meta))),
        )
        self._db.commit()
        return DemonstrationWriter(self, sid, meta, chunk_frames)

    def _finish(self, sid: str, frames: int, chunks: int, outcome: str) -> None:
        self._db.execute(
            "UPDATE sessions SET frames=?, chunks=?, outcome=? WHERE id=?", (frames, chunks, outcome, sid)
        )
        self._db.commit()

    def sessions(self) -> list[dict[str, object]]:
        rows = self._db.execute(
            "SELECT id, created, frames, chunks, outcome, meta FROM sessions ORDER BY created"
        )
        return [
            {
                "id": r[0],
                "created": r[1],
                "frames": r[2],
                "chunks": r[3],
                "outcome": r[4],
                "meta": json.loads(r[5]),
            }
            for r in rows
        ]

    def delete(self, sid: str) -> None:
        shutil.rmtree(self.root / sid, ignore_errors=True)
        self._db.execute("DELETE FROM sessions WHERE id=?", (sid,))
        self._db.commit()

    def load(self, sid: str) -> Iterator[dict[str, np.ndarray]]:
        for chunk in sorted((self.root / sid).glob("chunk-*.npz")):
            with np.load(chunk) as data:
                yield {k: data[k] for k in data.files}

    def split(self, val_fraction: float, seed: int) -> tuple[list[str], list[str]]:
        """Split por sessão: frames vizinhos de uma corrida nunca caem em lados diferentes."""
        ids = [s["id"] for s in self.sessions() if s["outcome"] == "complete"]
        rng = random.Random(seed)
        rng.shuffle(ids)
        n_val = max(1, round(len(ids) * val_fraction)) if len(ids) > 1 else 0
        return sorted(ids[n_val:]), sorted(ids[:n_val])


class DemonstrationWriter:
    def __init__(self, store: DemonstrationStore, sid: str, meta: SessionMeta, chunk_frames: int) -> None:
        self.store, self.id, self.meta = store, sid, meta
        self.dir = store.root / sid
        self.dir.mkdir()
        self._chunk_frames = chunk_frames
        self._buf: dict[str, list[object]] = {
            k: [] for k in ("frames", "mask", "x", "y", "emu_frame", "lagged")
        }
        self.frames = 0
        self.chunks = 0
        self._last_emu_frame = -1

    def add(self, frame: np.ndarray, mask: int, x: int, y: int, emu_frame: int, lagged: bool) -> None:
        if frame.shape != self.meta.frame_shape or frame.dtype != np.uint8:
            raise ValueError(f"frame {frame.shape}/{frame.dtype} difere de {self.meta.frame_shape}/uint8")
        if emu_frame <= self._last_emu_frame:
            raise ValueError("frames do emulador fora de ordem")
        self._last_emu_frame = emu_frame
        for key, value in (
            ("frames", frame),
            ("mask", mask),
            ("x", x),
            ("y", y),
            ("emu_frame", emu_frame),
            ("lagged", lagged),
        ):
            self._buf[key].append(value)
        self.frames += 1
        if len(self._buf["frames"]) >= self._chunk_frames:
            self._flush()

    def _flush(self) -> None:
        if not self._buf["frames"]:
            return
        np.savez_compressed(
            self.dir / f"chunk-{self.chunks:05d}.npz",
            frames=np.stack(self._buf["frames"]),
            mask=np.asarray(self._buf["mask"], dtype=np.uint16),
            x=np.asarray(self._buf["x"], dtype=np.int8),
            y=np.asarray(self._buf["y"], dtype=np.int8),
            emu_frame=np.asarray(self._buf["emu_frame"], dtype=np.int64),
            lagged=np.asarray(self._buf["lagged"], dtype=bool),
        )
        self.chunks += 1
        for v in self._buf.values():
            v.clear()

    def close(self, outcome: str = "complete") -> None:
        self._flush()
        self.store._finish(self.id, self.frames, self.chunks, outcome)
