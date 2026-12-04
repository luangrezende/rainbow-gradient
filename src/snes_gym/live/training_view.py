"""Página local só do treino: todos os emuladores em grade, o papel de cada um e um resumo curto das tentativas.

Só escuta em 127.0.0.1. Lê a memória de quadros e os arquivos do run; não mexe no treino."""

from __future__ import annotations

import json
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from snes_gym.game import GameDefinition
from snes_gym.live.server import TrainingStrip, send_parts
from snes_gym.training import rival
from snes_gym.training.screens import grid

COLS = 4
GAP = 6
RECENT = 200


def training_page() -> bytes:
    return resources.files("snes_gym.live").joinpath("training.html").read_bytes()


def recent_speed(run: Path, updates: int = 8) -> float | None:
    """Passos por segundo nas últimas atualizações do PPO; a média desde o início esconde o ritmo de agora."""
    try:
        lines = (run / "updates.jsonl").read_text(encoding="utf-8").splitlines()[-updates:]
        first, last = (json.loads(line) for line in (lines[0], lines[-1]))
    except (OSError, ValueError, IndexError):
        return None
    elapsed = float(last["t"]) - float(first["t"])
    return round((int(last["timesteps"]) - int(first["timesteps"])) / elapsed, 1) if elapsed > 0 else None


def view_state(game: GameDefinition, recent: int = RECENT) -> dict[str, Any]:
    """Resumo do treino em andamento e como acabaram as últimas `recent` tentativas; sem treino, `running` falso."""
    summary = rival.training_summary(game, recent)
    state: dict[str, Any] = {"game": game.name, "cols": COLS, "gap": GAP, "running": summary is not None}
    if summary is None:
        return state
    run = rival.active_runs(game)[0]
    try:
        lines = (run / "episodes.jsonl").read_text(encoding="utf-8").splitlines()[-recent:]
        outcomes = Counter(json.loads(line).get("outcome", "") for line in lines if line.strip())
    except (OSError, ValueError):
        outcomes = Counter()
    total = max(sum(outcomes.values()), 1)
    state |= {
        "run": summary["run"],
        "episodes": summary["episodes"],
        "steps_per_s": recent_speed(run) or summary["steps_per_s"],
        "recent": sum(outcomes.values()),
        "median": summary["recent_median"],
        "best": summary["recent_best"],
        "died": round(100 * outcomes["failed"] / total),
        "stuck": round(100 * outcomes["timeout"] / total),
        "won": round(100 * outcomes["finished"] / total),
        "roles": summary["roles"],
        "personas": summary["personas"],
    }
    return state


class TrainingView:
    def __init__(self, game: GameDefinition, port: int = 18766, fps: float = 30.0) -> None:
        self.game = game
        self.grid = TrainingStrip(game.id, fps, compose=lambda frames: grid(frames, COLS, GAP))
        self.closing = threading.Event()
        self._http = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self._http.daemon_threads = True

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._http.server_address[1]}/"

    def start(self) -> TrainingView:
        threading.Thread(target=self._http.serve_forever, daemon=True).start()
        threading.Thread(
            target=self.grid.run, args=(self.closing,), name="training-grid", daemon=True
        ).start()
        return self

    def stop(self) -> None:
        self.closing.set()
        self._http.shutdown()
        self._http.server_close()

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        view = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:  # noqa: N802
                path = urlsplit(self.path).path
                if path == "/":
                    self._send("text/html; charset=utf-8", training_page())
                elif path == "/state":
                    self._send("application/json", json.dumps(view_state(view.game)).encode("utf-8"))
                elif path == "/grade":
                    send_parts(self, view.grid.wait, "image/jpeg", view.closing)
                else:
                    self.send_error(404)

            def _send(self, kind: str, body: bytes) -> None:
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

        return Handler
