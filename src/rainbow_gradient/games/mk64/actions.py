"""Espaço de ações discreto do Mario Kart 64.

Controles do jogo: A acelera, B freia/ré, R pula (segurar R numa curva = drift), Z usa item, stick X esterça.
O mapeamento precisa ser confirmado no spike com a ROM e o core escolhidos (docs/IMPLEMENTATION-STATUS.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from rainbow_gradient.core.contracts import ControllerCommand


class Throttle(StrEnum):
    ACCEL = "accel"
    COAST = "coast"
    BRAKE = "brake"


@dataclass(frozen=True, slots=True)
class KartAction:
    steer: float
    throttle: Throttle
    hop: bool = False
    item: bool = False

    def label(self) -> str:
        parts = [f"steer{self.steer:+.2f}", self.throttle.value]
        if self.hop:
            parts.append("hop")
        if self.item:
            parts.append("item")
        return " ".join(parts)


@dataclass(frozen=True, slots=True)
class ActionSetConfig:
    steer_levels: tuple[float, ...] = (-1.0, -0.5, 0.0, 0.5, 1.0)
    throttles: tuple[Throttle, ...] = (Throttle.ACCEL, Throttle.COAST, Throttle.BRAKE)
    drift: bool = False
    items: bool = False
    max_steer: int = 127

    def __post_init__(self) -> None:
        if not 3 <= len(self.steer_levels) <= 9:
            raise ValueError("use de 3 a 9 níveis de direção")
        if any(abs(s) > 1.0 for s in self.steer_levels) or len(set(self.steer_levels)) != len(
            self.steer_levels
        ):
            raise ValueError("níveis de direção devem ser únicos e estar em [-1, 1]")
        if not 1 <= self.max_steer <= 127:
            raise ValueError("max_steer fora da faixa do eixo do N64")


def build_action_set(cfg: ActionSetConfig) -> tuple[KartAction, ...]:
    actions = [KartAction(s, t) for s in cfg.steer_levels for t in cfg.throttles]
    if cfg.drift:
        actions += [KartAction(s, Throttle.ACCEL, hop=True) for s in cfg.steer_levels if s != 0.0]
    if cfg.items:
        actions.append(KartAction(0.0, Throttle.ACCEL, item=True))
    return tuple(actions)


def to_command(action: KartAction, player: int, max_steer: int) -> ControllerCommand:
    buttons = {
        "A": action.throttle is Throttle.ACCEL,
        "B": action.throttle is Throttle.BRAKE,
        "R": action.hop,
        "Z": action.item,
    }
    return ControllerCommand(player, buttons, {"X Axis": round(action.steer * max_steer), "Y Axis": 0})


def nearest_action(actions: tuple[KartAction, ...], command: ControllerCommand, max_steer: int) -> int:
    """Projeta o input humano no espaço discreto para rotular demonstrações (Behavior Cloning)."""
    b = command.buttons
    if b.get("A") and not b.get("B"):
        throttle = Throttle.ACCEL
    elif b.get("B"):
        throttle = Throttle.BRAKE
    else:
        throttle = Throttle.COAST
    steer = max(-1.0, min(1.0, command.axes.get("X Axis", 0) / max_steer))
    hop, item = bool(b.get("R")), bool(b.get("Z"))

    def cost(a: KartAction) -> float:
        penalty = 0.0 if a.throttle is throttle else 10.0
        penalty += 0.0 if a.hop == hop else 5.0
        penalty += 0.0 if a.item == item else 5.0
        return penalty + abs(a.steer - steer)

    return min(range(len(actions)), key=lambda i: cost(actions[i]))
