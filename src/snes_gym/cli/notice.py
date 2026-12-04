"""`snes-gym live-say` e `live-goal`: recado e meta de inscritos do dono na tela da live, a qualquer momento."""

from __future__ import annotations

import argparse
from typing import Any

from snes_gym.cli.common import EXIT_FAIL, emit
from snes_gym.live.notice import goal_path, notice_path, write_notice


def cmd_live_say(args: argparse.Namespace) -> int:
    shown = write_notice(notice_path(args.game), " ".join(args.text))
    emit({"status": "OK", "recado": shown or "(nenhum)"}, args.json)
    return 0


def cmd_live_goal(args: argparse.Namespace) -> int:
    if len(args.numbers) not in (0, 2) or (args.numbers and args.numbers[1] <= 0):
        emit(
            {"status": "FAIL", "erro": "use: live-goal <jogo> <inscritos> <meta> (meta > 0), ou sem números"},
            args.json,
        )
        return EXIT_FAIL
    shown = write_notice(goal_path(args.game), " ".join(str(n) for n in args.numbers))
    emit({"status": "OK", "meta": shown.replace(" ", "/") if shown else "(nenhuma)"}, args.json)
    return 0


def register(sub: Any) -> None:
    say = sub.add_parser("live-say", help="recado na tela da live (sem texto, tira o recado)")
    say.add_argument("game")
    say.add_argument("text", nargs="*", help="o recado; vazio tira o que está na tela")
    say.set_defaults(func=cmd_live_say)

    goal = sub.add_parser("live-goal", help="meta de inscritos na tela da live (sem números, tira a meta)")
    goal.add_argument("game")
    goal.add_argument("numbers", nargs="*", type=int, help="inscritos agora e a meta, ex.: 12 20")
    goal.set_defaults(func=cmd_live_goal)
