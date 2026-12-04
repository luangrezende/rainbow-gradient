"""Roda um roteiro de botões no EmuHawk real de um jogo e mostra os sinais da RAM: serve para gravar largadas e
conferir endereços antes de pô-los no preset.

    uv run python tools/route.py smw -*600 Start*4 -*120 B*4 snap:menu save:C:/tmp/x.State
    uv run python tools/route.py smw load:C:/tmp/x.State every:32 Right+Y*600 --probe 0x0071:u8

Passos, separados por espaço:
    Botões*N     segura os botões (Right+B; "-" = nenhum) por N quadros
    every:N      daqui em diante mostra os sinais a cada N quadros
    mem          mostra os sinais agora
    snap:nome    grava o quadro em <saída>/nome.png
    save:arq     grava savestate (caminho sem espaço)
    load:arq     carrega savestate
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from snes_gym.game import load_game
from snes_gym.session import instance

MAX_REPEAT = 16


def probes(raw: list[str]) -> list[tuple[str, int, str]]:
    out = []
    for item in raw:
        address, _, kind = item.partition(":")
        out.append((address, int(address, 16), kind or "u8"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game")
    ap.add_argument("steps", nargs="+")
    ap.add_argument("--probe", action="append", default=[], help="endereço extra da WRAM, ex.: 0x0071:u8")
    ap.add_argument("--speed", type=int, default=3200, help="velocidade do EmuHawk em %%")
    ap.add_argument("--out", type=Path, default=Path("artifacts/route"))
    args = ap.parse_args()

    game = load_game(args.game)
    fields = [(s.name, s.domain, int(s.address)) for s in game.signals if s.address is not None]
    kinds = [s.kind for s in game.signals if s.address is not None]
    extra = probes(args.probe)
    query = [(d, a, k) for (_, d, a), k in zip(fields, kinds, strict=True)] + [
        ("WRAM", a, k) for _, a, k in extra
    ]
    names = [n for n, _, _ in fields] + [n for n, _, _ in extra]
    args.out.mkdir(parents=True, exist_ok=True)

    inst = instance(game, args.out / "emu", hidden=True)
    link = inst.start()

    def show(tag: str) -> None:
        values = link.read_memory(query)
        print(tag, " ".join(f"{n}={int(v)}" for n, v in zip(names, values, strict=True)), flush=True)

    try:
        link.set_speed(args.speed)
        frame = None
        every = since = 0
        for step in args.steps:
            if step.startswith("snap:"):
                if frame is None:
                    raise SystemExit("snap antes de qualquer quadro: avance ou carregue um savestate antes")
                cv2.imwrite(str(args.out / f"{step[5:]}.png"), cv2.cvtColor(frame.pixels, cv2.COLOR_RGB2BGR))
            elif step.startswith("save:"):
                link.save_state(step[5:])
            elif step.startswith("load:"):
                frame = link.load_state(step[5:])
            elif step.startswith("every:"):
                every = int(step[6:])
            elif step == "mem":
                show("mem")
            else:
                held, _, count = step.partition("*")
                buttons = {} if held == "-" else dict.fromkeys(held.split("+"), True)
                left = int(count)
                while left > 0:
                    n = min(MAX_REPEAT, left, every or MAX_REPEAT)
                    frame = link.step(buttons, n)
                    left -= n
                    since += n
                    if every and since >= every:
                        since = 0
                        show(f"{step}@{int(count) - left}")
        show("fim")
    finally:
        inst.stop()


if __name__ == "__main__":
    main()
