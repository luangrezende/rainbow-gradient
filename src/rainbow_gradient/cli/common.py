from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from rainbow_gradient.bridge.launcher import EmuHawkInstance
from rainbow_gradient.settings import Settings, data_home

EXIT_OK, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 3


def emit(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return
    for key, value in payload.items():
        print(f"{key:>18}: {value}")


def blocked(reason: str, as_json: bool) -> int:
    emit({"status": "BLOCKED", "motivo": reason}, as_json)
    return EXIT_BLOCKED


def instance_dir(prefix: str) -> Path:
    return data_home() / "instances" / f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}"


def emuhawk_path() -> Path | None:
    s = Settings.load()
    return Path(s.emuhawk_path) if s.emuhawk_path and Path(s.emuhawk_path).is_file() else None


def rom_path() -> Path | None:
    s = Settings.load()
    return Path(s.rom_path) if s.rom_path and Path(s.rom_path).is_file() else None


def game_instance(prefix: str, player: int, timeout_ms: int = 5000, **kwargs: Any) -> EmuHawkInstance | None:
    """EmuHawk com a ROM configurada; None quando falta o emulador ou a ROM (o comando vira BLOCKED)."""
    emu, rom = emuhawk_path(), rom_path()
    if emu is None or rom is None:
        return None
    return EmuHawkInstance(emu, rom, instance_dir(prefix), player=player, timeout_ms=timeout_ms, **kwargs)
