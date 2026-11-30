"""Linha de comando `rainbow-gradient`. Saída humana por padrão, JSON com --json; código 3 = BLOCKED."""

from __future__ import annotations

import argparse

from rainbow_gradient.cli import diagnostics, smk, workers
from rainbow_gradient.cli.common import EXIT_BLOCKED, EXIT_FAIL, EXIT_OK

__all__ = ["EXIT_BLOCKED", "EXIT_FAIL", "EXIT_OK", "build_parser", "main"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rainbow-gradient", description="Neural Rival: rivais neurais locais."
    )
    parser.add_argument("--json", action="store_true", help="saída JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    diagnostics.register(sub)
    smk_commands = sub.add_parser(
        "smk", help="Super Mario Kart (SNES): preparo, baselines, treino, avaliação e o Rival"
    ).add_subparsers(dest="action", required=True)
    smk.register(smk_commands)
    workers.register(sub, smk_commands)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))
