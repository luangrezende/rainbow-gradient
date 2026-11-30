"""Jogo suportado por sistema do core: o adaptador de controle/viewport e a percepção com que a policy foi treinada."""

from __future__ import annotations

from dataclasses import dataclass, field

from rainbow_gradient.core.contracts import GameAdapter
from rainbow_gradient.games.mk64.adapter import MarioKart64
from rainbow_gradient.games.smk.adapter import TIME_TRIAL, VERSUS, SuperMarioKart
from rainbow_gradient.perception.pipeline import PerceptionConfig

SMK_PERCEPTION = PerceptionConfig(width=96, height=48, stack=4)


@dataclass(frozen=True, slots=True)
class GameProfile:
    name: str
    adapter: GameAdapter
    perception: PerceptionConfig = field(default_factory=PerceptionConfig)


__all__ = ["SMK_PERCEPTION", "TIME_TRIAL", "VERSUS", "GameProfile", "preview_profile", "profile_for_system"]


def profile_for_system(system_id: str) -> GameProfile:
    if system_id == "SNES":
        return GameProfile("Super Mario Kart", SuperMarioKart(), SMK_PERCEPTION)
    if system_id == "N64":
        return GameProfile("Mario Kart 64", MarioKart64())
    raise ValueError(f"nenhum jogo suportado no sistema {system_id}")


def preview_profile(system_id: str) -> GameProfile:
    """A prévia abre qualquer core (até o NullEmulator, sem ROM); fora do SNES usa o controle neutro do N64."""
    return profile_for_system("SNES" if system_id == "SNES" else "N64")
