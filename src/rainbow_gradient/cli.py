from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from rainbow_gradient import __version__
from rainbow_gradient.settings import Settings, data_home

EXIT_OK, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 3


def _emit(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return
    for key, value in payload.items():
        print(f"{key:>18}: {value}")


def _gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return "nvidia-smi ausente"
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.used,memory.total", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return out.stdout.strip() or out.stderr.strip()


def _torch() -> str:
    if importlib.util.find_spec("torch") is None:
        return "não instalado (extra ml)"
    import torch

    cuda = torch.cuda.is_available()
    return f"{torch.__version__} cuda={'sim' if cuda else 'não'}"


def _rom_status(rom: Path | None) -> str:
    """O emulador roda qualquer ROM; a integração só vale para jogo com adaptador e mapa de RAM verificado."""
    import hashlib
    import tomllib

    from rainbow_gradient.games.rom import inspect_rom
    from rainbow_gradient.training.smk import MEMORY_MAP

    if not (rom and rom.is_file()):
        return "BLOCKED: não configurada (config set --rom)"
    smk_sha1 = tomllib.loads(MEMORY_MAP.read_text(encoding="utf-8"))["rom_sha1"]
    if rom.stat().st_size <= 8 * 1024 * 1024 and hashlib.sha1(rom.read_bytes()).hexdigest() == smk_sha1:
        return f"{rom} (Super Mario Kart, SNES, mapa de RAM verificado)"
    try:
        info = inspect_rom(rom)
    except ValueError:
        return f"BLOCKED: {rom.name} não tem adaptador (só Super Mario Kart USA ou Mario Kart 64)"
    if not info.is_mario_kart_64:
        return f"BLOCKED: {info.internal_name or rom.name} não é Mario Kart 64"
    return f"{rom} (Mario Kart 64, {info.region})"


def cmd_doctor(args: argparse.Namespace) -> int:
    s = Settings.load()
    emu = Path(s.emuhawk_path) if s.emuhawk_path else None
    rom = Path(s.rom_path) if s.rom_path else None
    report: dict[str, Any] = {
        "rainbow-gradient": __version__,
        "python": platform.python_version(),
        "dados": str(data_home()),
        "gpu": _gpu(),
        "torch": _torch(),
        "emuhawk": str(emu) if emu and emu.is_file() else "BLOCKED: não configurado (config set --emuhawk)",
        "rom": _rom_status(rom),
    }
    blocked = not (emu and emu.is_file()) or str(report["rom"]).startswith("BLOCKED")
    report["integração"] = "BLOCKED" if blocked else "pronta para capture/controller test"
    _emit(report, args.json)
    return EXIT_BLOCKED if blocked else EXIT_OK


def cmd_config_set(args: argparse.Namespace) -> int:
    s = Settings.load()
    if args.emuhawk:
        p = Path(args.emuhawk)
        if not p.is_file():
            print(f"EmuHawk não encontrado: {p}", file=sys.stderr)
            return EXIT_FAIL
        s.emuhawk_path = str(p.resolve())
    if args.rom:
        p = Path(args.rom)
        if not p.is_file():
            print(f"ROM não encontrada: {p}", file=sys.stderr)
            return EXIT_FAIL
        s.rom_path = str(p.resolve())
    print(f"salvo em {s.save()}")
    return EXIT_OK


def cmd_game_validate(args: argparse.Namespace) -> int:
    from rainbow_gradient.games.rom import inspect_rom

    rom = Path(args.rom or Settings.load().rom_path or "")
    if not rom.is_file():
        _emit({"status": "BLOCKED", "motivo": "ROM não informada ou inexistente"}, args.json)
        return EXIT_BLOCKED
    info = inspect_rom(rom)
    report = asdict(info) | {"mario_kart_64": info.is_mario_kart_64}
    report["status"] = "PASS" if info.is_mario_kart_64 else "FAIL: não é Mario Kart 64"
    _emit(report, args.json)
    return EXIT_OK if info.is_mario_kart_64 else EXIT_FAIL


def _instance(player: int, timeout_ms: int) -> Any:
    from rainbow_gradient.bridge.launcher import EmuHawkInstance

    s = Settings.load()
    if not (s.emuhawk_path and Path(s.emuhawk_path).is_file() and s.rom_path and Path(s.rom_path).is_file()):
        return None
    workdir = data_home() / "instances" / time.strftime("%Y%m%d-%H%M%S")
    return EmuHawkInstance(
        Path(s.emuhawk_path), Path(s.rom_path), workdir, player=player, timeout_ms=timeout_ms
    )


def _pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def cmd_capture_test(args: argparse.Namespace) -> int:
    import cv2

    from rainbow_gradient.games.mk64.adapter import MarioKart64

    inst = _instance(args.player, 5000)
    if inst is None:
        _emit({"status": "BLOCKED", "motivo": "EmuHawk ou ROM ausentes (rode doctor)"}, args.json)
        return EXIT_BLOCKED
    game = MarioKart64()
    link = inst.start()
    rtts: list[float] = []
    try:
        frame = None
        for _ in range(args.steps):
            frame, _ = link.step(game.neutral(args.player), repeat=1)
            rtts.append(link.stats.last_rtt_ms)
        assert frame is not None
        out = inst.workdir / "capture.png"
        cv2.imwrite(str(out), cv2.cvtColor(frame.pixels, cv2.COLOR_RGB2BGR))
        report = {
            "status": "PASS (captura real; conferir imagem)",
            "hello": asdict(link.hello) if link.hello else None,
            "frame": f"{frame.pixels.shape[1]}x{frame.pixels.shape[0]}",
            "steps": len(rtts),
            "rtt_ms_p50": round(statistics.median(rtts), 2),
            "rtt_ms_p95": round(_pct(rtts, 0.95), 2),
            "imagem": str(out),
        }
    finally:
        inst.stop()
    _emit(report, args.json)
    return EXIT_OK


def cmd_bridge_smoke(args: argparse.Namespace) -> int:
    """EmuHawk real sem ROM (NullEmulator): prova socket, Lua, frameadvance e screenshot, não o jogo."""
    from rainbow_gradient.bridge.launcher import EmuHawkInstance
    from rainbow_gradient.core.contracts import ControllerCommand

    s = Settings.load()
    if not (s.emuhawk_path and Path(s.emuhawk_path).is_file()):
        _emit({"status": "BLOCKED", "motivo": "EmuHawk não configurado"}, args.json)
        return EXIT_BLOCKED
    workdir = data_home() / "instances" / ("smoke-" + time.strftime("%Y%m%d-%H%M%S"))
    inst = EmuHawkInstance(Path(s.emuhawk_path), None, workdir, player=args.player, timeout_ms=5000)
    t0 = time.perf_counter()
    link = inst.start(connect_timeout_s=120)
    connect_s = time.perf_counter() - t0
    rtts: list[float] = []
    frames: list[int] = []
    try:
        neutral = ControllerCommand(args.player, {}, {"X Axis": 0, "Y Axis": 0})
        frame = None
        for _ in range(args.steps):
            frame, reply = link.step(neutral, repeat=args.repeat)
            rtts.append(link.stats.last_rtt_ms)
            frames.append(reply.emu_frame)
        assert frame is not None
        advanced = [b - a for a, b in zip(frames, frames[1:], strict=False)]
        report = {
            "status": "PASS (ponte real com NullEmulator; jogo não testado)",
            "hello": asdict(link.hello) if link.hello else None,
            "conexão_s": round(connect_s, 2),
            "frame": f"{frame.pixels.shape[1]}x{frame.pixels.shape[0]}",
            "steps": len(rtts),
            "frames_por_step": sorted(set(advanced)),
            "rtt_ms_p50": round(statistics.median(rtts), 2),
            "rtt_ms_p95": round(_pct(rtts, 0.95), 2),
            "rtt_ms_max": round(max(rtts), 2),
        }
    finally:
        inst.stop()
    _emit(report, args.json)
    return EXIT_OK


PREVIEW_PROTOCOL = 1


def _png_b64(image: Any) -> str:
    import base64

    import cv2

    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise RuntimeError("falha ao codificar PNG")
    return base64.b64encode(buf.tobytes()).decode("ascii")


def cmd_preview(args: argparse.Namespace) -> int:
    """Worker do desktop: abre o EmuHawk e manda, em JSON por linha, o frame cru e a entrada exata da rede.

    Prévia limitada (--fps) e imagens pequenas; não é o caminho crítico de treino. Para com "stop" ou fim do stdin.
    """
    import threading

    import cv2
    import numpy as np

    from rainbow_gradient.bridge.launcher import EmuHawkInstance
    from rainbow_gradient.games.mk64.adapter import TIME_TRIAL, MarioKart64
    from rainbow_gradient.perception.pipeline import FrameStack, PerceptionConfig, preprocess

    def emit(payload: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps({"v": PREVIEW_PROTOCOL, **payload}, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    s = Settings.load()
    if not (s.emuhawk_path and Path(s.emuhawk_path).is_file()):
        emit({"type": "error", "message": "EmuHawk não configurado (rainbow-gradient config set --emuhawk)"})
        return EXIT_BLOCKED
    rom = Path(s.rom_path) if s.rom_path and Path(s.rom_path).is_file() else None
    mode = "rom" if rom else "null-emulator"
    stop = threading.Event()

    def watch_stdin() -> None:
        for line in sys.stdin:
            if line.strip() == "stop":
                break
        stop.set()

    threading.Thread(target=watch_stdin, daemon=True).start()
    workdir = data_home() / "instances" / ("preview-" + time.strftime("%Y%m%d-%H%M%S"))
    inst = EmuHawkInstance(Path(s.emuhawk_path), rom, workdir, player=args.player, timeout_ms=5000)
    emit({"type": "status", "state": "starting", "mode": mode})
    try:
        link = inst.start(connect_timeout_s=120)
    except Exception as exc:  # o desktop precisa ver o motivo, não um processo mudo
        emit({"type": "error", "message": f"EmuHawk não conectou: {exc}"})
        inst.stop()
        return EXIT_FAIL
    if link.hello and link.hello.system_id == "SNES":
        from rainbow_gradient.games.smk.adapter import SuperMarioKart

        game: Any = SuperMarioKart()
        perception = PerceptionConfig(width=96, height=48)
    else:
        game = MarioKart64()
        perception = PerceptionConfig()
    viewport = game.viewport(TIME_TRIAL, args.player)
    stack = FrameStack(perception)
    emit(
        {"type": "hello", "mode": mode, **asdict(link.hello)}
        if link.hello
        else {"type": "hello", "mode": mode}
    )
    interval = 1.0 / max(1, args.fps)
    rtts: list[float] = []
    last_emit = 0.0
    try:
        while not stop.is_set():
            frame, reply = link.step(game.neutral(args.player), repeat=1)
            rtts.append(link.stats.last_rtt_ms)
            obs = stack.push(preprocess(frame.pixels, viewport, perception))
            now = time.perf_counter()
            if now - last_emit < interval:
                continue
            last_emit = now
            tiles = np.concatenate(list(obs), axis=1)
            window = rtts[-120:]
            emit(
                {
                    "type": "frame",
                    "mode": mode,
                    "emu_frame": reply.emu_frame,
                    "lagged": reply.lagged,
                    "rtt_ms_p50": round(statistics.median(window), 2),
                    "rtt_ms_p95": round(_pct(window, 0.95), 2),
                    "raw_size": [int(frame.pixels.shape[1]), int(frame.pixels.shape[0])],
                    "raw_png": _png_b64(cv2.cvtColor(frame.pixels, cv2.COLOR_RGB2BGR)),
                    "net_shape": list(obs.shape),
                    "net_png": _png_b64(tiles),
                    "steps": len(rtts),
                }
            )
    except Exception as exc:  # erro do emulador vira estado visível na tela
        emit({"type": "error", "message": f"ponte caiu: {exc}"})
        return EXIT_FAIL
    finally:
        inst.stop()
        emit({"type": "stopped", "steps": len(rtts)})
    return EXIT_OK


def cmd_smk_prepare(args: argparse.Namespace) -> int:
    """Do savestate da tela de largada até o fim da contagem: o treino começa no GO, sem esperar o semáforo."""
    from rainbow_gradient.bridge.launcher import EmuHawkInstance
    from rainbow_gradient.core.contracts import ControllerCommand
    from rainbow_gradient.training.smk import START_STATE

    s = Settings.load()
    states = data_home() / "states"
    src = states / "smk-mc1-tt-start.State"
    if not src.is_file():
        _emit({"status": "BLOCKED", "motivo": f"falta {src}"}, args.json)
        return EXIT_BLOCKED
    inst = EmuHawkInstance(
        Path(s.emuhawk_path), Path(s.rom_path), data_home() / "instances" / "smk-prepare", player=1
    )
    link = inst.start()
    try:
        link.load_state(str(src))
        idle = ControllerCommand(1, {}, {})
        accel = ControllerCommand(1, {"B": True}, {})
        moved_at = None
        for i in range(120):
            link.step(accel, repeat=5)
            if link.read_memory("WRAM", 0x10EA, "u16le") > 0:
                moved_at = i
                break
        if moved_at is None:
            raise RuntimeError("o kart não saiu do lugar em 600 frames")
        link.load_state(str(src))
        for _ in range(moved_at):
            link.step(idle, repeat=5)
        link.save_state(str(states / START_STATE))
    finally:
        inst.stop()
    _emit({"status": "ok", "savestate": str(states / START_STATE), "frames_ate_go": moved_at * 5}, args.json)
    return EXIT_OK


def cmd_smk_baseline(args: argparse.Namespace) -> int:
    from rainbow_gradient.training.smk import (
        SmkRunConfig,
        baseline_policy,
        now_tag,
        open_env,
        run_episode,
        summarize,
        write_report,
    )

    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps)
    inst, env = open_env(run, data_home() / "instances" / f"baseline-{now_tag()}")
    rows = []
    t0 = time.perf_counter()
    try:
        for ep in range(args.episodes):
            rows.append(run_episode(env, baseline_policy(args.policy, env, args.seed + ep), args.seed + ep))
    finally:
        inst.stop()
    elapsed = time.perf_counter() - t0
    steps = sum(r.steps for r in rows)
    report = {
        "policy": args.policy,
        **summarize(rows),
        "steps_per_s": round(steps / elapsed, 1),
        "speed_percent": args.speed,
        "episodes_raw": [asdict(r) for r in rows],
    }
    write_report(data_home() / "reports" / f"smk-baseline-{args.policy}-{now_tag()}.json", report)
    _emit({k: v for k, v in report.items() if k != "episodes_raw"}, args.json)
    return EXIT_OK


def cmd_smk_train(args: argparse.Namespace) -> int:
    """PPO real no SMK com orçamento de tempo e de passos; salva checkpoint de retomada e relatório."""
    from stable_baselines3.common.monitor import Monitor

    from rainbow_gradient.learning.ppo import PpoConfig, make_ppo, save_for_resume
    from rainbow_gradient.training.smk import (
        SmkRunConfig,
        latest_baselines,
        now_tag,
        open_env,
        run_config_dict,
        write_report,
    )
    from rainbow_gradient.training.telemetry import TelemetryCallback, write_atomic

    tag = args.tag or now_tag()
    run_dir = data_home() / "runs" / f"smk-ppo-{tag}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "stop").unlink(missing_ok=True)
    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps)
    inst, env = open_env(run, run_dir / "emuhawk")
    write_atomic(
        run_dir / "meta.json",
        {
            "v": 1,
            "run": tag,
            "game": "Super Mario Kart (SNES)",
            "track": "Mario Circuit 1",
            "mode": "Time Trial",
            "method": "PPO",
            "started": time.time(),
            "minutes_budget": args.minutes,
            "resumed_from": args.resume or None,
            "speed_percent": args.speed,
            "actions": [a.label() for a in env.game.actions],
            "checkpoints_per_lap": 30,
            "baselines": latest_baselines(),
        },
    )
    menv = Monitor(env, str(run_dir / "monitor"), info_keywords=("best_progress", "laps"))
    cfg = PpoConfig(
        n_steps=args.n_steps,
        batch_size=128,
        n_epochs=4,
        learning_rate=2.5e-4,
        ent_coef=0.01,
        seed=args.seed,
        device="auto",
    )
    if args.resume:
        from stable_baselines3 import PPO

        model = PPO.load(args.resume, env=menv, device="auto")
    else:
        model = make_ppo(menv, cfg)
    deadline = time.monotonic() + args.minutes * 60
    telemetry = TelemetryCallback(run_dir, env.game, deadline=deadline)

    t0 = time.perf_counter()
    failure = None
    try:
        model.learn(total_timesteps=args.timesteps, callback=telemetry, reset_num_timesteps=not args.resume)
    except Exception as exc:  # o modelo ainda é salvo; o motivo vai para o relatório que o app mostra
        failure = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = time.perf_counter() - t0
        save_for_resume(model, run_dir / "model.zip", cfg)
        eps = menv.get_episode_rewards()
        report = {
            "run": tag,
            "timesteps": int(model.num_timesteps),
            "minutes": round(elapsed / 60, 1),
            "steps_per_s": round(model.num_timesteps / max(elapsed, 1e-9), 1),
            "episodes": len(eps),
            "stopped_by_user": (run_dir / "stop").exists(),
            "error": failure,
            "telemetry_errors": telemetry.telemetry_errors,
            "last_telemetry_error": telemetry.last_telemetry_error or None,
            "device": str(model.device),
            "config": run_config_dict(run),
            "ppo": asdict(cfg),
        }
        write_report(run_dir / "report.json", report)
        inst.stop()
    _emit(report, args.json)
    return EXIT_OK


def cmd_smk_watch(args: argparse.Namespace) -> int:
    """Worker do desktop: o modelo dirige em tempo real e cada frame vem com a decisão e a recompensa (JSON por linha)."""
    import threading

    import cv2
    import numpy as np
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import SmkRunConfig, now_tag, open_env
    from rainbow_gradient.training.telemetry import decision_snapshot, net_input_png, policy_view

    def emit(payload: dict[str, Any]) -> None:
        sys.stdout.write(json.dumps({"v": PREVIEW_PROTOCOL, **payload}, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    stop = threading.Event()

    def watch_stdin() -> None:
        for line in sys.stdin:
            if line.strip() == "stop":
                break
        stop.set()

    threading.Thread(target=watch_stdin, daemon=True).start()
    emit({"type": "status", "state": "starting", "mode": "policy"})
    try:
        model = PPO.load(args.model, device="auto")
        inst, env = open_env(
            SmkRunConfig(speed_percent=100, max_steps=args.max_steps),
            data_home() / "instances" / f"watch-{now_tag()}",
        )
    except Exception as exc:  # o desktop precisa ver o motivo, não um processo mudo
        emit({"type": "error", "message": f"não abriu o modelo ou o jogo: {exc}"})
        return EXIT_FAIL
    emit({"type": "hello", "mode": "policy", "model": args.model})
    interval = 1.0 / max(1, args.fps)
    last_emit, episode = 0.0, 0
    try:
        while not stop.is_set():
            obs, _ = env.reset(seed=episode)
            terms: dict[str, float] = {}
            step, done = 0, False
            while not done and not stop.is_set():
                probs, value = policy_view(model, obs)
                action = int(np.argmax(probs)) if args.deterministic else int(model.predict(obs)[0])
                obs, _, terminated, truncated, info = env.step(action)
                done = terminated or truncated
                step += 1
                for k, v in info["reward_terms"].items():
                    terms[k] = terms.get(k, 0.0) + v
                now = time.perf_counter()
                if now - last_emit < interval and not done:
                    continue
                last_emit = now
                link = env.link
                raw = env.last_frame
                frame_png = _png_b64(cv2.cvtColor(raw, cv2.COLOR_RGB2BGR)) if raw is not None else ""
                emit(
                    {
                        "type": "frame",
                        "mode": "policy",
                        "lagged": False,
                        "rtt_ms_p50": round(link.stats.last_rtt_ms, 2),
                        "rtt_ms_p95": round(link.stats.last_rtt_ms, 2),
                        "raw_size": [256, 224],
                        "raw_png": frame_png,
                        "net_shape": list(obs.shape),
                        "net_png": net_input_png(obs),
                        "steps": step,
                        "done": done,
                        "outcome": info.get("outcome", ""),
                        "policy": decision_snapshot(
                            env.game, action, probs, value, info, terms, episode, step
                        ),
                    }
                )
            episode += 1
    except Exception as exc:  # erro do emulador vira estado visível na tela
        emit({"type": "error", "message": f"ponte caiu: {exc}"})
        return EXIT_FAIL
    finally:
        inst.stop()
        emit({"type": "stopped", "steps": 0})
    return EXIT_OK


def cmd_smk_eval(args: argparse.Namespace) -> int:
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import (
        SmkRunConfig,
        now_tag,
        open_env,
        run_episode,
        summarize,
        write_report,
    )

    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps)
    inst, env = open_env(run, data_home() / "instances" / f"eval-{now_tag()}")
    model = PPO.load(args.model, device="auto")
    rows = []
    try:
        for ep in range(args.episodes):
            rows.append(
                run_episode(env, lambda o: int(model.predict(o, deterministic=True)[0]), args.seed + ep)
            )
    finally:
        inst.stop()
    report = {"model": args.model, **summarize(rows), "episodes_raw": [asdict(r) for r in rows]}
    write_report(data_home() / "reports" / f"smk-eval-{now_tag()}.json", report)
    _emit({k: v for k, v in report.items() if k != "episodes_raw"}, args.json)
    return EXIT_OK


def cmd_controller_test(args: argparse.Namespace) -> int:
    import cv2

    from rainbow_gradient.core.contracts import ControllerCommand

    inst = _instance(args.player, 5000)
    if inst is None:
        _emit({"status": "BLOCKED", "motivo": "EmuHawk ou ROM ausentes (rode doctor)"}, args.json)
        return EXIT_BLOCKED
    p = args.player
    script = [
        ("neutro", ControllerCommand(p, {}, {"X Axis": 0, "Y Axis": 0}), 30),
        ("acelera", ControllerCommand(p, {"A": True}, {"X Axis": 0, "Y Axis": 0}), 90),
        ("acelera-esquerda", ControllerCommand(p, {"A": True}, {"X Axis": -127, "Y Axis": 0}), 45),
        ("acelera-direita", ControllerCommand(p, {"A": True}, {"X Axis": 127, "Y Axis": 0}), 45),
        ("freia", ControllerCommand(p, {"B": True}, {"X Axis": 0, "Y Axis": 0}), 45),
        ("pulo-drift", ControllerCommand(p, {"A": True, "R": True}, {"X Axis": 127, "Y Axis": 0}), 45),
    ]
    shots: list[str] = []
    link = inst.start()
    try:
        for name, cmd, frames in script:
            frame = None
            for _ in range(frames // 3):
                frame, _ = link.step(cmd, repeat=3)
            assert frame is not None
            out = inst.workdir / f"controller-{name}.png"
            cv2.imwrite(str(out), cv2.cvtColor(frame.pixels, cv2.COLOR_RGB2BGR))
            shots.append(str(out))
    finally:
        inst.stop()
    _emit(
        {"status": "NOT VERIFIED: conferir as imagens (efeito do comando no kart)", "imagens": shots},
        args.json,
    )
    return EXIT_OK


def cmd_evolve_sanity(args: argparse.Namespace) -> int:
    """Prova de que o algoritmo evolutivo aprende num ambiente padrão do Gymnasium (não é Mario Kart)."""
    import gymnasium as gym

    from rainbow_gradient.learning.evolution import EvolutionConfig, Evolver, MlpPolicy

    env = gym.make(args.env)
    n_in = int(env.observation_space.shape[0])
    n_out = int(env.action_space.n)
    cfg = EvolutionConfig(
        method=args.method,
        population=args.population,
        generations=args.generations,
        episodes_per_eval=3,
        max_steps=500,
        seed=args.seed,
    )
    evolver = Evolver(cfg, lambda rng: MlpPolicy((n_in, 16, n_out), rng=rng))
    rows: list[dict[str, Any]] = []

    def log(rec: Any) -> None:
        rows.append(asdict(rec))
        if not args.json:
            print(
                f"ger {rec.generation:3d}  melhor {rec.best:7.1f}  mediana {rec.median:7.1f}  sigma {rec.sigma}"
            )

    state = evolver.run(env, log)
    env.close()
    if args.json:
        print(json.dumps({"history": rows, "champion_fitness": state.champion_fitness}, indent=2))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rainbow-gradient", description="Neural Rival: rivais neurais locais."
    )
    parser.add_argument("--json", action="store_true", help="saída JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="diagnóstico do ambiente").set_defaults(func=cmd_doctor)

    cfg = sub.add_parser("config", help="configuração local").add_subparsers(dest="action", required=True)
    cs = cfg.add_parser("set", help="define caminhos do EmuHawk e da ROM")
    cs.add_argument("--emuhawk")
    cs.add_argument("--rom")
    cs.set_defaults(func=cmd_config_set)

    game = sub.add_parser("game", help="jogos").add_subparsers(dest="action", required=True)
    gv = game.add_parser("validate", help="identifica a ROM sem copiar")
    gv.add_argument("--game", default="mk64", choices=["mk64"])
    gv.add_argument("--rom")
    gv.set_defaults(func=cmd_game_validate)

    cap = sub.add_parser("capture", help="captura").add_subparsers(dest="action", required=True)
    ct = cap.add_parser("test", help="abre o EmuHawk, captura frames e mede latência")
    ct.add_argument("--player", type=int, default=1)
    ct.add_argument("--steps", type=int, default=300)
    ct.set_defaults(func=cmd_capture_test)

    br = sub.add_parser("bridge", help="ponte com o EmuHawk").add_subparsers(dest="action", required=True)
    bs = br.add_parser("smoke", help="EmuHawk real sem ROM: socket, Lua, frameadvance, screenshot")
    bs.add_argument("--player", type=int, default=2)
    bs.add_argument("--steps", type=int, default=300)
    bs.add_argument("--repeat", type=int, default=1)
    bs.set_defaults(func=cmd_bridge_smoke)

    pv = sub.add_parser("preview", help="worker do desktop: frames e entrada da rede em JSON por linha")
    pv.add_argument("--player", type=int, default=2)
    pv.add_argument("--fps", type=int, default=12)
    pv.set_defaults(func=cmd_preview)

    smk = sub.add_parser(
        "smk", help="Super Mario Kart (SNES): preparo, baselines, treino e avaliação"
    ).add_subparsers(dest="action", required=True)
    sp = smk.add_parser("prepare", help="cria o savestate do GO a partir do da largada")
    sp.set_defaults(func=cmd_smk_prepare)
    sb = smk.add_parser("baseline", help="roda uma baseline (aleatória ou só acelera) e mede")
    sb.add_argument("--policy", choices=["random", "accelerate"], required=True)
    sb.add_argument("--episodes", type=int, default=5)
    sb.add_argument("--seed", type=int, default=0)
    sb.add_argument("--speed", type=int, default=800)
    sb.add_argument("--max-steps", type=int, default=1500)
    sb.set_defaults(func=cmd_smk_baseline)
    st = smk.add_parser("train", help="PPO real com orçamento (minutos e passos)")
    st.add_argument("--minutes", type=float, required=True)
    st.add_argument("--timesteps", type=int, default=1_000_000)
    st.add_argument("--n-steps", type=int, default=1024)
    st.add_argument("--seed", type=int, default=0)
    st.add_argument("--speed", type=int, default=800)
    st.add_argument("--max-steps", type=int, default=1500)
    st.add_argument("--tag", default="")
    st.add_argument("--resume", default="")
    st.set_defaults(func=cmd_smk_train)
    sw = smk.add_parser("watch", help="worker do desktop: o modelo dirige em tempo real com telemetria")
    sw.add_argument("--model", required=True)
    sw.add_argument("--fps", type=int, default=12)
    sw.add_argument("--max-steps", type=int, default=1500)
    sw.add_argument("--stochastic", dest="deterministic", action="store_false")
    sw.set_defaults(func=cmd_smk_watch)
    se = smk.add_parser("eval", help="avalia um modelo PPO salvo, determinístico")
    se.add_argument("--model", required=True)
    se.add_argument("--episodes", type=int, default=5)
    se.add_argument("--seed", type=int, default=100)
    se.add_argument("--speed", type=int, default=800)
    se.add_argument("--max-steps", type=int, default=1500)
    se.set_defaults(func=cmd_smk_eval)

    ctl = sub.add_parser("controller", help="controle").add_subparsers(dest="action", required=True)
    ctt = ctl.add_parser("test", help="envia um roteiro de comandos à porta indicada")
    ctt.add_argument("--player", type=int, default=1)
    ctt.set_defaults(func=cmd_controller_test)

    ev = sub.add_parser("evolve-sanity", help="neuroevolução no CartPole (sanidade do algoritmo)")
    ev.add_argument("--env", choices=["CartPole-v1", "Acrobot-v1"], default="Acrobot-v1")
    ev.add_argument("--method", choices=["genetic", "es"], default="genetic")
    ev.add_argument("--population", type=int, default=30)
    ev.add_argument("--generations", type=int, default=15)
    ev.add_argument("--seed", type=int, default=0)
    ev.set_defaults(func=cmd_evolve_sanity)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
