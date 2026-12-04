"""`snes-gym live-session`: mantém o worker da live no ar sem trocar de cena no OBS.

Reabre o worker quando ele sai e, ao aparecer o arquivo `restart` na pasta da live do jogo, troca o processo para
carregar código novo; `stop` encerra a sessão. O overlay reconecta sozinho ao servidor novo.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from snes_gym.paths import data_home

POLL_S = 0.5
GRACE_S = 10.0
QUICK_EXIT_S = 30.0
MAX_BACKOFF_S = 30.0


class _Process(Protocol):
    def poll(self) -> int | None: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
    def wait(self, timeout: float | None = None) -> int: ...


def control_dir(game_id: str) -> Path:
    return data_home() / "live" / game_id


def _stop(child: _Process) -> None:
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=GRACE_S)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def supervise(
    command: list[str],
    control: Path,
    *,
    spawn: Callable[[list[str]], _Process],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    log: Callable[[str], None] = print,
) -> int:
    """Roda `command` até aparecer `control/stop`. Saída rápida e seguida espera mais a cada vez (até 30 s), para um
    worker que não sobe não virar laço apertado."""
    control.mkdir(parents=True, exist_ok=True)
    stop, restart = control / "stop", control / "restart"
    stop.unlink(missing_ok=True)
    restart.unlink(missing_ok=True)
    backoff = 0.0
    while True:
        started = clock()
        child = spawn(command)
        log(f"worker da live aberto: {' '.join(command)}")
        while True:
            if stop.exists():
                stop.unlink(missing_ok=True)
                _stop(child)
                log("sessão da live encerrada")
                return 0
            if restart.exists():
                restart.unlink(missing_ok=True)
                _stop(child)
                log("worker da live reaberto a pedido")
                backoff = 0.0
                break
            code = child.poll()
            if code is not None:
                quick = clock() - started < QUICK_EXIT_S
                backoff = min(MAX_BACKOFF_S, backoff * 2 or 1.0) if quick else 0.0
                log(f"worker da live saiu (código {code}); reabre em {backoff:.0f} s")
                if backoff:
                    sleep(backoff)
                break
            sleep(POLL_S)


def _spawn(command: list[str]) -> Any:
    # stdin aberto: o worker trata EOF no stdin como pedido do app para sair.
    return subprocess.Popen(command, stdin=subprocess.PIPE)


def cmd_live_session(args: argparse.Namespace) -> int:
    command = [sys.executable, "-m", "snes_gym.cli", "live", args.game, *args.live_args]
    return supervise(command, control_dir(args.game), spawn=_spawn)


def register(sub: Any) -> None:
    ls = sub.add_parser(
        "live-session",
        help="mantém a live no ar: reabre o worker se ele sair e troca o processo ao criar o arquivo restart",
    )
    ls.add_argument("game")
    ls.add_argument("live_args", nargs=argparse.REMAINDER, help="argumentos repassados ao snes-gym live")
    ls.set_defaults(func=cmd_live_session)
