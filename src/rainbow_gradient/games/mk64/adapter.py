from __future__ import annotations

from dataclasses import dataclass, field

from rainbow_gradient.core.contracts import FULL_FRAME, ControllerCommand, Rect
from rainbow_gradient.games.mk64.actions import ActionSetConfig, KartAction, build_action_set, to_command

TIME_TRIAL = "time-trial"
VERSUS = "versus"


class ViewportNotCalibrated(RuntimeError):
    pass


@dataclass(slots=True)
class MarioKart64:
    """Adaptador do MK64. Viewport do VS vem da calibração feita no spike, nunca de suposição."""

    actions_cfg: ActionSetConfig = field(default_factory=ActionSetConfig)
    versus_viewports: dict[int, Rect] = field(default_factory=dict)
    game_id: str = "mk64"
    actions: tuple[KartAction, ...] = field(init=False)

    def __post_init__(self) -> None:
        self.actions = build_action_set(self.actions_cfg)
        ports = sorted(self.versus_viewports)
        for i, a in enumerate(ports):
            for b in ports[i + 1 :]:
                if self.versus_viewports[a].intersects(self.versus_viewports[b]):
                    raise ValueError(f"viewports de P{a} e P{b} se sobrepõem")

    @property
    def action_count(self) -> int:
        return len(self.actions)

    def decode_action(self, index: int, player: int) -> ControllerCommand:
        if not 0 <= index < len(self.actions):
            raise IndexError(f"ação {index} fora do espaço (0..{len(self.actions) - 1})")
        return to_command(self.actions[index], player, self.actions_cfg.max_steer)

    def neutral(self, player: int) -> ControllerCommand:
        return ControllerCommand(
            player, {"A": False, "B": False, "R": False, "Z": False}, {"X Axis": 0, "Y Axis": 0}
        )

    def viewport(self, mode: str, player: int) -> Rect:
        if mode == TIME_TRIAL:
            return FULL_FRAME
        if mode == VERSUS:
            if player not in self.versus_viewports:
                raise ViewportNotCalibrated(f"viewport do P{player} no VS ainda não foi calibrada")
            return self.versus_viewports[player]
        raise ValueError(f"modo desconhecido: {mode}")
