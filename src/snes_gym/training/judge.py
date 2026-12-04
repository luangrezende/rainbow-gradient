"""Juiz do treino: avalia cada checkpoint assim que ele fica pronto e promove o Rival na hora, para a live trocar
para a melhor versão no próximo episódio em vez de esperar o fim do treino."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from snes_gym.game import GameDefinition
from snes_gym.training import rival
from snes_gym.training.telemetry import append_jsonl


class CheckpointJudge:
    def __init__(
        self, game: GameDefinition, run_dir: Path, interval_s: float = 15.0, settle_s: float = 10.0
    ) -> None:
        self.game, self.run_dir = game, run_dir
        self.interval_s, self.settle_s = interval_s, settle_s
        self._judged = {r["source"] for r in rival.judged_rows(run_dir)}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> CheckpointJudge:
        self._thread = threading.Thread(target=self._loop, name="checkpoint-judge", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Espera a avaliação em curso terminar: o emulador de avaliação é um só por jogo."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            self.judge_ready()

    def judge_ready(self) -> list[dict[str, Any]]:
        now = time.time()
        ready = [
            c
            for c in sorted((self.run_dir / "checkpoints").glob("model_*.zip"), key=rival.checkpoint_steps)
            if now - c.stat().st_mtime >= self.settle_s
        ]
        rows = []
        for checkpoint in ready:
            source = f"{self.run_dir.name}/{checkpoint.name}"
            if source in self._judged or self._stop.is_set():
                continue
            # Avaliação que falha não derruba o treino; o fim do treino tenta de novo.
            try:
                row = {"source": source, **rival.consider(self.game, str(checkpoint), source=source)}
            except Exception as exc:
                row = {"source": source, "error": f"{type(exc).__name__}: {exc}"}
            append_jsonl(self.run_dir / "promotion.jsonl", row)
            self._judged.add(source)
            rows.append(row)
        return rows
