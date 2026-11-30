"""Workers que o desktop abre e lê linha a linha: prévia da câmera, IA dirigindo e corrida contra o Rival."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path
from typing import Any

from rainbow_gradient.cli.common import (
    EXIT_BLOCKED,
    EXIT_FAIL,
    EXIT_OK,
    emuhawk_path,
    instance_dir,
    rom_path,
)
from rainbow_gradient.runtime.worker import RttWindow, Throttle, WorkerChannel, net_input_png, rgb_png_b64
from rainbow_gradient.settings import data_home

VERSUS_START_STATE = "smk-mc1-vs-start.State"


def _frame_message(mode: str, frame: Any, obs: Any, steps: int, rtt: RttWindow) -> dict[str, Any]:
    p50, p95 = rtt.summary()
    return {
        "type": "frame",
        "mode": mode,
        "emu_frame": frame.emu_frame,
        "lagged": frame.lagged,
        "rtt_ms_p50": round(p50, 2),
        "rtt_ms_p95": round(p95, 2),
        "raw_size": [int(frame.pixels.shape[1]), int(frame.pixels.shape[0])],
        "raw_png": rgb_png_b64(frame.pixels),
        "net_shape": list(obs.shape),
        "net_png": net_input_png(obs),
        "steps": steps,
    }


def cmd_preview(args: argparse.Namespace) -> int:
    """Abre o EmuHawk com controle neutro e mostra o frame cru e a entrada exata da rede (sem IA)."""
    from rainbow_gradient.bridge.launcher import EmuHawkInstance
    from rainbow_gradient.games.catalog import TIME_TRIAL, preview_profile
    from rainbow_gradient.perception.pipeline import FrameStack, preprocess

    channel = WorkerChannel()
    emu = emuhawk_path()
    if emu is None:
        channel.error("EmuHawk não configurado (rainbow-gradient config set --emuhawk)")
        return EXIT_BLOCKED
    rom = rom_path()
    mode = "rom" if rom else "null-emulator"
    channel.listen_for_stop()
    inst = EmuHawkInstance(emu, rom, instance_dir("preview"), player=args.player, timeout_ms=5000)
    channel.emit({"type": "status", "state": "starting", "mode": mode})
    try:
        link = inst.start(connect_timeout_s=120)
    except Exception as exc:  # o desktop precisa ver o motivo, não um processo mudo
        channel.error(f"EmuHawk não conectou: {exc}")
        inst.stop()
        return EXIT_FAIL
    hello = asdict(link.hello) if link.hello else {}
    channel.emit({"type": "hello", "mode": mode, **hello})
    profile = preview_profile(link.hello.system_id if link.hello else "")
    game, perception = profile.adapter, profile.perception
    viewport = game.viewport(TIME_TRIAL, args.player)
    stack = FrameStack(perception)
    throttle, rtt = Throttle(args.fps), RttWindow()
    steps = 0
    try:
        while not channel.stop.is_set():
            frame, _ = link.step(game.neutral(args.player), repeat=1)
            rtt.add(link.stats.last_step_rtt_ms)
            steps += 1
            obs = stack.push(preprocess(frame.pixels, viewport, perception))
            if throttle.ready():
                channel.emit(_frame_message(mode, frame, obs, steps, rtt))
    except Exception as exc:  # erro do emulador vira estado visível na tela
        channel.error(f"ponte caiu: {exc}")
        return EXIT_FAIL
    finally:
        inst.stop()
        channel.emit({"type": "stopped", "steps": steps})
    return EXIT_OK


def cmd_smk_watch(args: argparse.Namespace) -> int:
    """O modelo dirige o Time Trial em tempo real; cada frame vem com a decisão e a recompensa."""
    import numpy as np
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import SmkRunConfig, open_env
    from rainbow_gradient.training.telemetry import decision_snapshot, policy_view

    channel = WorkerChannel()
    channel.listen_for_stop()
    channel.emit({"type": "status", "state": "starting", "mode": "policy"})
    try:
        model = PPO.load(args.model, device="auto")
        run = SmkRunConfig(speed_percent=100, max_steps=args.max_steps, curriculum=False)
        inst, env = open_env(run, instance_dir("watch"))
    except Exception as exc:  # o desktop precisa ver o motivo, não um processo mudo
        channel.error(f"não abriu o modelo ou o jogo: {exc}")
        return EXIT_FAIL
    channel.emit({"type": "hello", "mode": "policy", "model": args.model})
    throttle, rtt = Throttle(args.fps), RttWindow()
    episode, total_steps = 0, 0
    try:
        while not channel.stop.is_set():
            obs, _ = env.reset(seed=episode)
            terms: dict[str, float] = {}
            step, done = 0, False
            while not done and not channel.stop.is_set():
                probs, value = policy_view(model, obs)
                action = int(np.argmax(probs)) if args.deterministic else int(model.predict(obs)[0])
                obs, _, terminated, truncated, info = env.step(action)
                done = terminated or truncated
                step += 1
                total_steps += 1
                rtt.add(env.link.stats.last_step_rtt_ms)
                for key, amount in info["reward_terms"].items():
                    terms[key] = terms.get(key, 0.0) + amount
                if not throttle.ready(force=done):
                    continue
                message = _frame_message("policy", env.last_frame, obs, step, rtt)
                channel.emit(
                    message
                    | {
                        "done": done,
                        "outcome": info.get("outcome", ""),
                        "policy": decision_snapshot(
                            env.game, action, probs, value, info, terms, episode, step
                        ),
                    }
                )
            episode += 1
    except Exception as exc:  # erro do emulador vira estado visível na tela
        channel.error(f"ponte caiu: {exc}")
        return EXIT_FAIL
    finally:
        inst.stop()
        channel.emit({"type": "stopped", "steps": total_steps})
    return EXIT_OK


def cmd_smk_play(args: argparse.Namespace) -> int:
    """Corrida contra o Rival: você no P1 (teclado/controle no BizHawk), a IA no P2 vendo só a metade de baixo.

    Velocidade normal, sem savestate depois da largada, sem RAM na decisão. Se a resposta da IA atrasar, o Lua solta o
    P2 e o jogo segue; o P1 nunca é tocado.
    """
    import numpy as np
    from stable_baselines3 import PPO

    from rainbow_gradient.bridge.launcher import EmuHawkInstance, two_player_config
    from rainbow_gradient.games.catalog import SMK_PERCEPTION
    from rainbow_gradient.games.smk.adapter import VERSUS, VERSUS_VIEWPORTS, SuperMarioKart
    from rainbow_gradient.perception.pipeline import FrameStack, preprocess
    from rainbow_gradient.training.champion import champion_model
    from rainbow_gradient.training.telemetry import decision_snapshot, policy_view

    channel = WorkerChannel()
    champion = champion_model() if args.model == "champion" else None
    model_path = str(champion) if champion else args.model
    state = data_home() / "states" / VERSUS_START_STATE
    emu, rom = emuhawk_path(), rom_path()
    if emu is None or rom is None or not state.is_file() or not Path(model_path).is_file():
        channel.error(
            f"falta o EmuHawk, a ROM, o modelo ({model_path}) ou a largada do Match Race ({state.name})"
        )
        return EXIT_BLOCKED
    channel.listen_for_stop()
    channel.emit({"type": "status", "state": "starting", "mode": "versus"})
    game = SuperMarioKart(versus_viewports=VERSUS_VIEWPORTS)
    perception = SMK_PERCEPTION
    inst = EmuHawkInstance(
        emu,
        rom,
        instance_dir("play"),
        player=2,
        timeout_ms=args.watchdog_ms,
        config=two_player_config(emu, data_home() / "emu" / "rainbow-gradient-emuhawk-2p.ini"),
    )
    try:
        model = PPO.load(model_path, device="auto")
        link = inst.start()
        frame = link.load_state(str(state))
    except Exception as exc:  # o desktop precisa ver o motivo, não um processo mudo
        channel.error(f"não abriu a corrida: {exc}")
        inst.stop()
        return EXIT_FAIL
    channel.emit({"type": "hello", "mode": "versus", "model": model_path})
    viewport = game.viewport(VERSUS, 2)
    stack = FrameStack(perception)
    obs = stack.reset(preprocess(frame.pixels, viewport, perception))
    throttle, rtt = Throttle(args.fps), RttWindow()
    step = 0
    try:
        while not channel.stop.is_set():
            probs, value = policy_view(model, obs)
            action = int(np.argmax(probs))
            frame, _ = link.step(game.decode_action(action, 2), repeat=4)
            obs = stack.push(preprocess(frame.pixels, viewport, perception))
            rtt.add(link.stats.last_step_rtt_ms)
            step += 1
            if throttle.ready():
                snapshot = decision_snapshot(game, action, probs, value, {}, {}, 0, step)
                channel.emit(_frame_message("versus", frame, obs, step, rtt) | {"policy": snapshot})
    except Exception as exc:  # erro do emulador vira estado visível na tela
        channel.error(f"ponte caiu: {exc}")
        return EXIT_FAIL
    finally:
        inst.stop()
        channel.emit({"type": "stopped", "steps": step})
    return EXIT_OK


def register(sub: Any, smk: Any) -> None:
    pv = sub.add_parser("preview", help="worker do desktop: frames e entrada da rede em JSON por linha")
    pv.add_argument("--player", type=int, default=2)
    pv.add_argument("--fps", type=int, default=12)
    pv.set_defaults(func=cmd_preview)

    sw = smk.add_parser("watch", help="worker do desktop: o modelo dirige em tempo real com telemetria")
    sw.add_argument("--model", required=True)
    sw.add_argument("--fps", type=int, default=12)
    sw.add_argument("--max-steps", type=int, default=1500)
    sw.add_argument("--stochastic", dest="deterministic", action="store_false")
    sw.set_defaults(func=cmd_smk_watch)

    spl = smk.add_parser(
        "play", help="corrida contra o Rival: você no P1, a IA no P2 (Match Race 2 jogadores)"
    )
    spl.add_argument("--model", default="champion")
    spl.add_argument("--fps", type=int, default=12)
    spl.add_argument(
        "--watchdog-ms", type=int, default=150, help="sem resposta da IA nesse tempo, o P2 fica neutro"
    )
    spl.set_defaults(func=cmd_smk_play)
