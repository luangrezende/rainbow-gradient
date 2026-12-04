"""Recado do dono na tela da live: o texto do arquivo `aviso.txt` na pasta da live do jogo."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path

from snes_gym.paths import data_home

MAX_NOTICE = 140
NOTICE_NAME = "aviso.txt"
GOAL_NAME = "meta.txt"


def notice_path(game_id: str) -> Path:
    return data_home() / "live" / game_id / NOTICE_NAME


def goal_path(game_id: str) -> Path:
    return data_home() / "live" / game_id / GOAL_NAME


def parse_goal(text: str) -> dict[str, int] | None:
    """Meta de inscritos "atual meta" ("12 20"); qualquer outra coisa tira a meta da tela."""
    parts = text.split()
    if len(parts) != 2 or not all(p.isdigit() for p in parts):
        return None
    have, goal = int(parts[0]), int(parts[1])
    return {"have": have, "goal": goal} if goal > 0 else None


def clean(text: str) -> str:
    return " ".join(text.split())[:MAX_NOTICE]


def write_notice(path: Path, text: str) -> str:
    """Grava o recado (vazio apaga o arquivo) e devolve o texto como a live vai mostrar."""
    shown = clean(text)
    if not shown:
        path.unlink(missing_ok=True)
        return ""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".tmp")
    partial.write_text(shown, encoding="utf-8")
    os.replace(partial, path)
    return shown


class NoticeFile:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._shown: str | None = None

    def poll(self) -> str | None:
        """O recado atual quando mudou desde a última leitura; senão None."""
        try:
            text = clean(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            text = ""
        except (OSError, UnicodeDecodeError):
            return None
        if text == self._shown:
            return None
        self._shown = text
        return text


def watch_notice(
    path: Path, publish: Callable[[str], None], stop: threading.Event, every: float = 0.5
) -> None:
    notice = NoticeFile(path)
    while True:
        text = notice.poll()
        if text is not None:
            publish(text)
        if stop.wait(every):
            return
