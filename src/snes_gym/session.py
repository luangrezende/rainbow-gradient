from __future__ import annotations

from pathlib import Path

from snes_gym.bridge.launcher import EmuHawkInstance
from snes_gym.env import GameEnv
from snes_gym.game import GameDefinition, GameError
from snes_gym.paths import Settings


def emuhawk() -> Path:
    path = Settings.load().emuhawk()
    if path is None:
        raise GameError("EmuHawk não configurado (snes-gym config set --emuhawk)")
    return path


def instance(
    game: GameDefinition,
    workdir: Path,
    *,
    player: int = 1,
    timeout_ms: int = 5000,
    sound: bool = False,
    hidden: bool = False,
) -> EmuHawkInstance:
    if not game.rom or not Path(game.rom).is_file():
        raise GameError(f"{game.name}: ROM não encontrada ({game.rom or 'não definida'})")
    return EmuHawkInstance(
        emuhawk(), Path(game.rom), workdir, player=player, timeout_ms=timeout_ms, sound=sound, hidden=hidden
    )


def open_env(
    game: GameDefinition,
    workdir: Path,
    *,
    speed_percent: int | None = None,
    max_steps: int | None = None,
    sound: bool = False,
    hidden: bool = False,
) -> tuple[EmuHawkInstance, GameEnv]:
    """EmuHawk com a ROM do jogo, conferida pelo SHA-1 que o core calcula, e o ambiente de treino ligado nele."""
    inst = instance(game, workdir, sound=sound, hidden=hidden)
    link = inst.start()
    try:
        assert link.hello is not None
        if link.hello.system_id != "SNES":
            raise GameError(f"a ROM abriu como {link.hello.system_id}, não SNES")
        if game.rom_sha1 and link.hello.rom_hash.lower() != game.rom_sha1:
            raise GameError(
                "a ROM aberta não é a do jogo (SHA-1 diferente): os endereços da RAM não valem para ela"
            )
        link.set_speed(speed_percent or game.speed_percent)
        return inst, GameEnv(link, game, max_steps=max_steps)
    except Exception:
        inst.stop()
        raise
