"""Super Mario Kart (SNES): preparo das largadas, baselines, treino PPO, avaliação e o Rival (campeão)."""

from __future__ import annotations

import argparse
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from rainbow_gradient.cli.common import (
    EXIT_BLOCKED,
    EXIT_FAIL,
    EXIT_OK,
    blocked,
    emit,
    game_instance,
    instance_dir,
)
from rainbow_gradient.settings import data_home


def cmd_prepare(args: argparse.Namespace) -> int:
    """Do savestate da tela de largada até o fim da contagem: o treino começa no GO, sem esperar o semáforo."""
    from rainbow_gradient.core.contracts import ControllerCommand
    from rainbow_gradient.training.smk import GRID_STATE, START_STATE, load_memory_map

    states = data_home() / "states"
    grid = states / GRID_STATE
    if not grid.is_file():
        return blocked(f"falta {grid}", args.json)
    inst = game_instance("smk-prepare", player=1)
    if inst is None:
        return blocked("EmuHawk ou ROM ausentes (rode doctor)", args.json)
    link = inst.start()
    try:
        assert link.hello is not None
        speed = load_memory_map(link.hello.rom_hash).speed
        if speed is None:
            raise RuntimeError("o mapa de RAM do SMK não tem o campo speed")
        link.load_state(str(grid))
        idle = ControllerCommand(1, {}, {})
        accelerate = ControllerCommand(1, {"B": True}, {})
        moved_at = None
        for i in range(120):
            link.step(accelerate, repeat=5)
            if link.read_memory(speed.domain, speed.address, speed.kind) > 0:
                moved_at = i
                break
        if moved_at is None:
            raise RuntimeError("o kart não saiu do lugar em 600 frames")
        link.load_state(str(grid))
        for _ in range(moved_at):
            link.step(idle, repeat=5)
        link.save_state(str(states / START_STATE))
    finally:
        inst.stop()
    emit({"status": "ok", "savestate": str(states / START_STATE), "frames_ate_go": moved_at * 5}, args.json)
    return EXIT_OK


def cmd_baseline(args: argparse.Namespace) -> int:
    from rainbow_gradient.training.smk import (
        SmkRunConfig,
        baseline_policy,
        now_tag,
        open_env,
        run_episode,
        summarize,
        write_report,
    )

    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps, curriculum=False)
    inst, env = open_env(run, instance_dir("baseline"))
    rows = []
    started = time.perf_counter()
    try:
        for ep in range(args.episodes):
            rows.append(run_episode(env, baseline_policy(args.policy, env, args.seed + ep), args.seed + ep))
    finally:
        inst.stop()
    elapsed = time.perf_counter() - started
    report = {
        "policy": args.policy,
        **summarize(rows),
        "steps_per_s": round(sum(r.steps for r in rows) / elapsed, 1),
        "speed_percent": args.speed,
        "episodes_raw": [asdict(r) for r in rows],
    }
    write_report(data_home() / "reports" / f"smk-baseline-{args.policy}-{now_tag()}.json", report)
    emit({k: v for k, v in report.items() if k != "episodes_raw"}, args.json)
    return EXIT_OK


def _resolve_resume(value: str) -> str | None:
    """Caminho do modelo a continuar: '' começa do zero; 'champion' é o Rival atual (None se ainda não existe)."""
    if value != "champion":
        return value
    from rainbow_gradient.training.champion import champion_model

    champion = champion_model()
    return str(champion) if champion else None


def _promote(run_dir: Path) -> dict[str, Any]:
    from rainbow_gradient.training import champion

    candidates = [run_dir / "model.zip", *sorted((run_dir / "checkpoints").glob("model_*.zip"))]
    verdicts = [champion.consider(str(c), source=f"{run_dir.name}/{c.name}") for c in candidates]
    current = champion.current()
    return {
        "promotion": [{k: v for k, v in vd.items() if k != "champion_before"} for vd in verdicts],
        "champion_after": current["metrics_view"] if current else None,
    }


def cmd_train(args: argparse.Namespace) -> int:
    """PPO real no SMK com orçamento de tempo e de passos; salva checkpoint de retomada e relatório."""
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import CallbackList, CheckpointCallback
    from stable_baselines3.common.monitor import Monitor

    from rainbow_gradient.learning.ppo import PpoConfig, make_ppo, save_for_resume
    from rainbow_gradient.training.smk import (
        CHECKPOINTS_PER_LAP,
        SmkRunConfig,
        latest_baselines,
        now_tag,
        open_env,
        run_config_dict,
        with_offroad_penalty,
        write_report,
    )
    from rainbow_gradient.training.telemetry import TelemetryCallback, write_atomic

    tag = args.tag or now_tag()
    resume_from = _resolve_resume(args.resume) if args.resume else None
    if args.resume and resume_from is None:
        return blocked("ainda não há campeão (rode smk promote)", args.json)
    run_dir = data_home() / "runs" / f"smk-ppo-{tag}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "stop").unlink(missing_ok=True)
    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps)
    if args.offroad_penalty is not None:
        run = with_offroad_penalty(run, args.offroad_penalty)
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
            "resumed_from": resume_from,
            "learning_rate": args.learning_rate,
            "target_kl": args.target_kl,
            "speed_percent": args.speed,
            "actions": [a.label() for a in env.game.actions],
            "checkpoints_per_lap": CHECKPOINTS_PER_LAP,
            "baselines": latest_baselines(),
            "reward_weights": asdict(run.oracle.weights),
            "start_states": [Path(p).stem for p in env.cfg.start_states],
        },
    )
    monitored = Monitor(env, str(run_dir / "monitor"), info_keywords=("best_progress", "laps"))
    cfg = PpoConfig(
        n_steps=args.n_steps,
        batch_size=128,
        n_epochs=4,
        learning_rate=args.learning_rate,
        ent_coef=0.01,
        target_kl=args.target_kl,
        seed=args.seed,
        device="auto",
    )
    if resume_from:
        # Taxa e teto de KL valem para este treino, não os gravados no modelo antigo.
        model = PPO.load(
            resume_from,
            env=monitored,
            device="auto",
            custom_objects={
                "learning_rate": cfg.learning_rate,
                "lr_schedule": lambda _progress: cfg.learning_rate,
                "target_kl": cfg.target_kl,
            },
        )
    else:
        model = make_ppo(monitored, cfg)
    telemetry = TelemetryCallback(run_dir, env.game, deadline=time.monotonic() + args.minutes * 60)
    checkpoints = CheckpointCallback(
        save_freq=args.checkpoint_every, save_path=str(run_dir / "checkpoints"), name_prefix="model"
    )

    started = time.perf_counter()
    steps_before = int(model.num_timesteps)
    failure = None
    try:
        model.learn(
            total_timesteps=args.timesteps,
            callback=CallbackList([telemetry, checkpoints]),
            reset_num_timesteps=not resume_from,
        )
    except Exception as exc:  # o modelo ainda é salvo; o motivo vai para o relatório que o app mostra
        failure = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        elapsed = time.perf_counter() - started
        save_for_resume(model, run_dir / "model.zip", cfg)
        trained = int(model.num_timesteps) - steps_before
        report: dict[str, Any] = {
            "run": tag,
            "timesteps": int(model.num_timesteps),
            "timesteps_this_run": trained,
            "minutes": round(elapsed / 60, 1),
            "steps_per_s": round(trained / max(elapsed, 1e-9), 1),
            "episodes": len(monitored.get_episode_rewards()),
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
    if args.auto_promote:
        report |= _promote(run_dir)
        write_report(run_dir / "report.json", report)
    emit(report, args.json)
    return EXIT_OK


def cmd_curriculum(args: argparse.Namespace) -> int:
    """Cria largadas no meio da pista: o modelo dirige do GO (determinístico) e o estado é salvo na 1ª volta,
    no asfalto, quando o checkpoint pedido aparece. Só para treino controlado."""
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import ASPHALT_SURFACE, CHECKPOINTS_PER_LAP, SmkRunConfig, open_env

    model = PPO.load(args.model, device="auto")
    run = SmkRunConfig(speed_percent=800, max_steps=args.max_steps, curriculum=False)
    inst, env = open_env(run, instance_dir("curriculum"))
    wanted = sorted(set(args.checkpoints))
    saved: dict[int, str] = {}
    try:
        obs, _ = env.reset(seed=0)
        for _ in range(args.max_steps):
            obs, _, terminated, truncated, _ = env.step(int(model.predict(obs, deterministic=True)[0]))
            signals = env.progress.read(env.link)
            checkpoint = round(signals.lap_progress * CHECKPOINTS_PER_LAP) % CHECKPOINTS_PER_LAP
            first_lap = signals.game_lap == 0 and not signals.before_start
            if (
                first_lap
                and checkpoint in wanted
                and checkpoint not in saved
                and signals.surface == ASPHALT_SURFACE
            ):
                path = data_home() / "states" / f"smk-mc1-tt-cp{checkpoint:02d}.State"
                env.link.save_state(str(path))
                saved[checkpoint] = str(path)
            if len(saved) == len(wanted) or terminated or truncated:
                break
    finally:
        inst.stop()
    missing = [cp for cp in wanted if cp not in saved]
    emit({"status": "ok" if not missing else "parcial", "salvos": saved, "faltaram": missing}, args.json)
    return EXIT_OK if not missing else EXIT_FAIL


def cmd_eval(args: argparse.Namespace) -> int:
    from stable_baselines3 import PPO

    from rainbow_gradient.training.smk import (
        SmkRunConfig,
        now_tag,
        open_env,
        run_episode,
        summarize,
        write_report,
    )

    run = SmkRunConfig(speed_percent=args.speed, max_steps=args.max_steps, curriculum=False)
    inst, env = open_env(run, instance_dir("eval"))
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
    emit({k: v for k, v in report.items() if k != "episodes_raw"}, args.json)
    return EXIT_OK


def cmd_promote(args: argparse.Namespace) -> int:
    from rainbow_gradient.training import champion

    emit(champion.consider(args.model, source=args.source or args.model, name=args.name), args.json)
    return EXIT_OK


def cmd_champion(args: argparse.Namespace) -> int:
    from rainbow_gradient.training import champion

    current = champion.current()
    if current is None:
        emit({"status": "sem campeão", "dica": "rainbow-gradient smk promote --model <model.zip>"}, args.json)
        return EXIT_BLOCKED
    emit({k: v for k, v in current.items() if k != "metrics"}, args.json)
    return EXIT_OK


def register(smk: Any) -> None:
    smk.add_parser("prepare", help="cria o savestate do GO a partir do da largada").set_defaults(
        func=cmd_prepare
    )

    sb = smk.add_parser("baseline", help="roda uma baseline (aleatória ou só acelera) e mede")
    sb.add_argument("--policy", choices=["random", "accelerate"], required=True)
    sb.add_argument("--episodes", type=int, default=5)
    sb.add_argument("--seed", type=int, default=0)
    sb.add_argument("--speed", type=int, default=800)
    sb.add_argument("--max-steps", type=int, default=1500)
    sb.set_defaults(func=cmd_baseline)

    st = smk.add_parser("train", help="PPO real com orçamento (minutos e passos)")
    st.add_argument("--minutes", type=float, required=True)
    st.add_argument("--timesteps", type=int, default=1_000_000)
    st.add_argument("--n-steps", type=int, default=1024)
    st.add_argument("--seed", type=int, default=0)
    st.add_argument("--speed", type=int, default=800)
    st.add_argument("--max-steps", type=int, default=1500)
    st.add_argument("--tag", default="")
    st.add_argument("--resume", default="", help="model.zip para continuar, ou 'champion' para o campeão")
    st.add_argument(
        "--offroad-penalty",
        type=float,
        default=None,
        help="penalidade por passo na areia (padrão do jogo se omitido)",
    )
    st.add_argument("--learning-rate", type=float, default=1e-4)
    st.add_argument(
        "--target-kl", type=float, default=0.02, help="interrompe a atualização que muda demais a policy"
    )
    st.add_argument(
        "--checkpoint-every", type=int, default=50_000, help="salva um checkpoint a cada N passos"
    )
    st.add_argument(
        "--no-auto-promote",
        dest="auto_promote",
        action="store_false",
        help="não avalia o final e os checkpoints contra o campeão",
    )
    st.set_defaults(func=cmd_train)

    se = smk.add_parser("eval", help="avalia um modelo PPO salvo, determinístico")
    se.add_argument("--model", required=True)
    se.add_argument("--episodes", type=int, default=5)
    se.add_argument("--seed", type=int, default=100)
    se.add_argument("--speed", type=int, default=800)
    se.add_argument("--max-steps", type=int, default=1500)
    se.set_defaults(func=cmd_eval)

    sc = smk.add_parser("curriculum", help="cria largadas no meio da pista com um modelo treinado")
    sc.add_argument("--model", required=True)
    sc.add_argument("--checkpoints", type=int, nargs="+", default=[15, 16, 17])
    sc.add_argument("--max-steps", type=int, default=600)
    sc.set_defaults(func=cmd_curriculum)

    spr = smk.add_parser(
        "promote", help="avalia um modelo no jogo e o promove a campeão (Rival) se for melhor"
    )
    spr.add_argument("--model", required=True)
    spr.add_argument("--source", default="")
    spr.add_argument("--name", default="Rival")
    spr.set_defaults(func=cmd_promote)

    smk.add_parser("champion", help="mostra o campeão atual e o histórico").set_defaults(func=cmd_champion)
