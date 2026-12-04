"""Grava a coleção de cenas "SNES Gym" do OBS: Começando, Ao vivo e Pausa.

As páginas são feitas para 1920 × 1080; num canvas maior o navegador do OBS renderiza no tamanho do canvas com zoom,
para o texto sair nítido. Áudio do PC e microfone entram mudos: só o som do jogo (o EmuHawk da live) vai para a
transmissão até o dono ligar o resto. Não toca no perfil (conta do YouTube, chave, codificador).

Uso: uv run python tools/obs_scenes.py [--canvas 2560x1440]
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import uuid
from pathlib import Path

from snes_gym.bridge.launcher import LIVE_EXE

NAME = "SNES Gym"
PAGE = (1920, 1080)
OVERLAY_URL = "http://127.0.0.1:18765/"


def obs_home() -> Path:
    return Path(os.environ["APPDATA"]) / "obs-studio"


def active_canvas() -> tuple[int, int]:
    """Tamanho base do perfil em uso no OBS; sem perfil legível, 1920 × 1080."""
    home = obs_home()
    general = configparser.ConfigParser(strict=False, interpolation=None)
    general.read([home / "global.ini", home / "user.ini"], encoding="utf-8-sig")
    profile = general.get("Basic", "ProfileDir", fallback="") or general.get("Basic", "Profile", fallback="")
    basic = configparser.ConfigParser(strict=False, interpolation=None)
    basic.read(home / "basic" / "profiles" / profile / "basic.ini", encoding="utf-8-sig")
    return basic.getint("Video", "BaseCX", fallback=PAGE[0]), basic.getint(
        "Video", "BaseCY", fallback=PAGE[1]
    )


def source(kind: str, name: str, settings: dict, **extra: object) -> dict:
    return {
        "id": kind,
        "versioned_id": kind,
        "name": name,
        "uuid": str(uuid.uuid4()),
        "settings": settings,
        "enabled": True,
        "muted": False,
        "volume": 1.0,
        "mixers": 255,
        "flags": 0,
        "sync": 0,
        **extra,
    }


def browser(name: str, url: str, canvas: tuple[int, int]) -> dict:
    zoom = canvas[0] / PAGE[0]
    return source(
        "browser_source",
        name,
        {
            "url": url,
            "is_local_file": False,
            "width": canvas[0],
            "height": canvas[1],
            "fps_custom": True,
            "fps": 60,
            "reroute_audio": False,
            "shutdown": False,
            "restart_when_active": False,
            "css": f"html {{ zoom: {zoom:.7f}; }} body {{ margin: 0; overflow: hidden; }}",
        },
    )


def scene(name: str, members: list[dict], key: str) -> dict:
    items = [
        {
            "name": m["name"],
            "source_uuid": m["uuid"],
            "id": i + 1,
            "visible": True,
            "locked": True,
            "pos": {"x": 0.0, "y": 0.0},
            "scale": {"x": 1.0, "y": 1.0},
            "rot": 0.0,
            "align": 5,
            "bounds_type": 0,
            "crop_left": 0,
            "crop_top": 0,
            "crop_right": 0,
            "crop_bottom": 0,
            "scale_filter": "disable",
            "blend_method": "default",
            "blend_type": "normal",
        }
        for i, m in enumerate(members)
    ]
    hotkey = {"OBSBasic.SelectScene": [{"control": True, "alt": True, "key": key}]}
    return source(
        "scene", name, {"id_counter": len(items), "custom_size": False, "items": items}, hotkeys=hotkey
    )


def collection(canvas: tuple[int, int], pause_page: Path) -> dict:
    pause_url = pause_page.resolve().as_uri()
    overlay = browser("Overlay da live", OVERLAY_URL, canvas)
    game_audio = source(
        "wasapi_process_output_capture",
        "Som do jogo",
        {"window": f"BizHawk:WindowsForms10.Window.8.app.0:{LIVE_EXE}", "priority": 2},
    )
    starting = browser("Tela de início", f"{pause_url}?modo=inicio", canvas)
    pause = browser("Tela de pausa", pause_url, canvas)
    scenes = [
        scene("Começando", [starting], "OBS_KEY_1"),
        scene("Ao vivo", [overlay, game_audio], "OBS_KEY_2"),
        scene("Pausa", [pause], "OBS_KEY_3"),
    ]
    desktop = source("wasapi_output_capture", "Áudio do PC", {"device_id": "default"}, muted=True)
    mic = source("wasapi_input_capture", "Microfone", {"device_id": "default"}, muted=True)
    fade = {"id": "fade_transition", "name": "Desvanecer", "settings": {}}
    return {
        "name": NAME,
        "current_scene": "Começando",
        "current_program_scene": "Começando",
        "scene_order": [{"name": s["name"]} for s in scenes],
        "sources": [*scenes, overlay, game_audio, starting, pause],
        "groups": [],
        "DesktopAudioDevice1": desktop,
        "AuxAudioDevice1": mic,
        "transitions": [fade],
        "current_transition": "Desvanecer",
        "transition_duration": 300,
        "quick_transitions": [],
        "preview_locked": False,
        "scaling_enabled": False,
        "modules": {},
        "version": 2,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--canvas", help="LARGURAxALTURA do canvas do OBS (padrão: o do perfil em uso)")
    args = parser.parse_args()
    canvas = tuple(int(v) for v in args.canvas.lower().split("x")) if args.canvas else active_canvas()
    root = Path(__file__).resolve().parents[1]
    data = collection(canvas, root / "src" / "snes_gym" / "live" / "pause.html")  # type: ignore[arg-type]
    target = obs_home() / "basic" / "scenes" / "SNES_Gym.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
    print(f"coleção '{NAME}' gravada em {target} (canvas {canvas[0]}x{canvas[1]})")


if __name__ == "__main__":
    main()
