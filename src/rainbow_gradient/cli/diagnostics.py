"""Comandos de ambiente e de prova da integração: doctor, config, ROM, ponte, captura, controle e evolução."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import platform
import shutil
import statistics
import subprocess
import sys
import time
import tomllib
from dataclasses import asdict
from pathlib import Path
from typing import Any

from rainbow_gradient import __version__
from rainbow_gradient.cli.common import (
    EXIT_BLOCKED,
    EXIT_FAIL,
    EXIT_OK,
    blocked,
    emit,
    emuhawk_path,
    game_instance,
    instance_dir,
    rom_path,
)
from rainbow_gradient.runtime.worker import percentile
from rainbow_gradient.settings import Settings, data_home

MAX_SNES_ROM_BYTES = 8 * 1024 * 1024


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

    return f"{torch.__version__} cuda={'sim' if torch.cuda.is_available() else 'não'}"


def rom_status(rom: Path | None) -> str:
    """O emulador roda qualquer ROM; a integração só vale para jogo com adaptador e mapa de RAM verificado."""
    from rainbow_gradient.games.rom import inspect_rom
    from rainbow_gradient.training.smk import MEMORY_MAP

    if rom is None:
        return "BLOCKED: não configurada (config set --rom)"
    smk_sha1 = tomllib.loads(MEMORY_MAP.read_text(encoding="utf-8"))["rom_sha1"]
    if rom.stat().st_size <= MAX_SNES_ROM_BYTES and hashlib.sha1(rom.read_bytes()).hexdigest() == smk_sha1:
        return f"{rom} (Super Mario Kart, SNES, mapa de RAM verificado)"
    try:
        info = inspect_rom(rom)
    except ValueError:
        return f"BLOCKED: {rom.name} não tem adaptador (só Super Mario Kart USA ou Mario Kart 64)"
    if not info.is_mario_kart_64:
        return f"BLOCKED: {info.internal_name or rom.name} não é Mario Kart 64"
    return f"{rom} (Mario Kart 64, {info.region})"


def cmd_doctor(args: argparse.Namespace) -> int:
    emu, rom = emuhawk_path(), rom_path()
    report: dict[str, Any] = {
        "rainbow-gradient": __version__,
        "python": platform.python_version(),
        "dados": str(data_home()),
        "gpu": _gpu(),
        "torch": _torch(),
        "emuhawk": str(emu) if emu else "BLOCKED: não configurado (config set --emuhawk)",
        "rom": rom_status(rom),
    }
    is_blocked = emu is None or str(report["rom"]).startswith("BLOCKED")
    report["integração"] = "BLOCKED" if is_blocked else "pronta para capture/controller test"
    emit(report, args.json)
    return EXIT_BLOCKED if is_blocked else EXIT_OK


def cmd_config_set(args: argparse.Namespace) -> int:
    settings = Settings.load()
    for value, label, attr in ((args.emuhawk, "EmuHawk", "emuhawk_path"), (args.rom, "ROM", "rom_path")):
        if not value:
            continue
        path = Path(value)
        if not path.is_file():
            print(f"{label} não encontrado: {path}", file=sys.stderr)
            return EXIT_FAIL
        setattr(settings, attr, str(path.resolve()))
    print(f"salvo em {settings.save()}")
    return EXIT_OK


def cmd_game_validate(args: argparse.Namespace) -> int:
    from rainbow_gradient.games.rom import inspect_rom

    rom = Path(args.rom) if args.rom else rom_path()
    if rom is None or not rom.is_file():
        return blocked("ROM não informada ou inexistente", args.json)
    info = inspect_rom(rom)
    report = asdict(info) | {"mario_kart_64": info.is_mario_kart_64}
    report["status"] = "PASS" if info.is_mario_kart_64 else "FAIL: não é Mario Kart 64"
    emit(report, args.json)
    return EXIT_OK if info.is_mario_kart_64 else EXIT_FAIL


def _latency(rtts: list[float]) -> dict[str, float]:
    return {
        "rtt_ms_p50": round(statistics.median(rtts), 2),
        "rtt_ms_p95": round(percentile(rtts, 0.95), 2),
        "rtt_ms_max": round(max(rtts), 2),
    }


def _save_rgb(path: Path, pixels: Any) -> str:
    import cv2

    cv2.imwrite(str(path), cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR))
    return str(path)


def cmd_capture_test(args: argparse.Namespace) -> int:
    from rainbow_gradient.games.catalog import profile_for_system

    inst = game_instance("capture", args.player)
    if inst is None:
        return blocked("EmuHawk ou ROM ausentes (rode doctor)", args.json)
    link = inst.start()
    rtts: list[float] = []
    try:
        assert link.hello is not None
        game = profile_for_system(link.hello.system_id).adapter
        frame = None
        for _ in range(args.steps):
            frame, _ = link.step(game.neutral(args.player), repeat=1)
            rtts.append(link.stats.last_rtt_ms)
        assert frame is not None
        report = {
            "status": "PASS (captura real; conferir imagem)",
            "hello": asdict(link.hello),
            "frame": f"{frame.pixels.shape[1]}x{frame.pixels.shape[0]}",
            "steps": len(rtts),
            **_latency(rtts),
            "imagem": _save_rgb(inst.workdir / "capture.png", frame.pixels),
        }
    finally:
        inst.stop()
    emit(report, args.json)
    return EXIT_OK


def cmd_bridge_smoke(args: argparse.Namespace) -> int:
    """EmuHawk real sem ROM (NullEmulator): prova socket, Lua, frameadvance e screenshot, não o jogo."""
    from rainbow_gradient.bridge.launcher import EmuHawkInstance
    from rainbow_gradient.core.contracts import ControllerCommand

    emu = emuhawk_path()
    if emu is None:
        return blocked("EmuHawk não configurado", args.json)
    inst = EmuHawkInstance(emu, None, instance_dir("smoke"), player=args.player, timeout_ms=5000)
    started = time.perf_counter()
    link = inst.start(connect_timeout_s=120)
    connect_s = time.perf_counter() - started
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
            **_latency(rtts),
        }
    finally:
        inst.stop()
    emit(report, args.json)
    return EXIT_OK


def cmd_controller_test(args: argparse.Namespace) -> int:
    """Aperta cada ação do jogo na porta indicada e salva um frame por ação; o efeito no kart se confere olhando."""
    from rainbow_gradient.games.catalog import profile_for_system

    inst = game_instance("controller", args.player)
    if inst is None:
        return blocked("EmuHawk ou ROM ausentes (rode doctor)", args.json)
    shots: list[str] = []
    link = inst.start()
    try:
        assert link.hello is not None
        game = profile_for_system(link.hello.system_id).adapter
        script = [("neutro", game.neutral(args.player))] + [
            (action.label().replace(" ", "-"), game.decode_action(i, args.player))
            for i, action in enumerate(game.actions)  # type: ignore[attr-defined]
        ]
        for name, command in script:
            frame = None
            for _ in range(args.frames // 3):
                frame, _ = link.step(command, repeat=3)
            assert frame is not None
            shots.append(_save_rgb(inst.workdir / f"controller-{name}.png", frame.pixels))
    finally:
        inst.stop()
    emit(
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
        emit({"history": rows, "champion_fitness": state.champion_fitness}, True)
    return EXIT_OK


def register(sub: Any) -> None:
    sub.add_parser("doctor", help="diagnóstico do ambiente").set_defaults(func=cmd_doctor)

    config = sub.add_parser("config", help="configuração local").add_subparsers(dest="action", required=True)
    cs = config.add_parser("set", help="define caminhos do EmuHawk e da ROM")
    cs.add_argument("--emuhawk")
    cs.add_argument("--rom")
    cs.set_defaults(func=cmd_config_set)

    game = sub.add_parser("game", help="jogos").add_subparsers(dest="action", required=True)
    gv = game.add_parser("validate", help="identifica uma ROM de Mario Kart 64 sem copiá-la")
    gv.add_argument("--rom")
    gv.set_defaults(func=cmd_game_validate)

    capture = sub.add_parser("capture", help="captura").add_subparsers(dest="action", required=True)
    ct = capture.add_parser("test", help="abre o EmuHawk, captura frames e mede latência")
    ct.add_argument("--player", type=int, default=1)
    ct.add_argument("--steps", type=int, default=300)
    ct.set_defaults(func=cmd_capture_test)

    bridge = sub.add_parser("bridge", help="ponte com o EmuHawk").add_subparsers(dest="action", required=True)
    bs = bridge.add_parser("smoke", help="EmuHawk real sem ROM: socket, Lua, frameadvance, screenshot")
    bs.add_argument("--player", type=int, default=2)
    bs.add_argument("--steps", type=int, default=300)
    bs.add_argument("--repeat", type=int, default=1)
    bs.set_defaults(func=cmd_bridge_smoke)

    controller = sub.add_parser("controller", help="controle").add_subparsers(dest="action", required=True)
    ctt = controller.add_parser("test", help="aperta cada ação do jogo na porta indicada e salva os frames")
    ctt.add_argument("--player", type=int, default=1)
    ctt.add_argument("--frames", type=int, default=45, help="frames segurando cada ação")
    ctt.set_defaults(func=cmd_controller_test)

    ev = sub.add_parser("evolve-sanity", help="neuroevolução num ambiente padrão (sanidade do algoritmo)")
    ev.add_argument("--env", choices=["CartPole-v1", "Acrobot-v1"], default="Acrobot-v1")
    ev.add_argument("--method", choices=["genetic", "es"], default="genetic")
    ev.add_argument("--population", type=int, default=30)
    ev.add_argument("--generations", type=int, default=15)
    ev.add_argument("--seed", type=int, default=0)
    ev.set_defaults(func=cmd_evolve_sanity)
