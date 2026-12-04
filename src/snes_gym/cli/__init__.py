"""Linha de comando `snes-gym`. Saída humana por padrão, JSON com --json; código 3 = BLOCKED."""

from __future__ import annotations

import argparse

from snes_gym.cli import notice, run, session, setup, workers
from snes_gym.cli.common import EXIT_FAIL, emit
from snes_gym.game import GameError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="snes-gym", description="Treina redes neurais em jogos de SNES.")
    parser.add_argument("--json", action="store_true", help="saída JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    setup.register(sub)
    run.register(sub)
    workers.register(sub)
    session.register(sub)
    notice.register(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except GameError as exc:
        emit({"status": "FAIL", "reason": str(exc)}, args.json)
        return EXIT_FAIL
