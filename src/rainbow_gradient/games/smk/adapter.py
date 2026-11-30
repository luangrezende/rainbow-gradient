"""Super Mario Kart (SNES): ações discretas sobre os botões reais do controle e viewport por jogador.

Controles confirmados no jogo: B acelera, Y freia, direcional esquerda/direita esterça, R pula (segurar = derrapar),
A usa item. Viewports medidas no frame 256x224 do core: na corrida de 1 jogador a visão do piloto é a metade de
cima e a de baixo é o mapa.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from rainbow_gradient.core.contracts import ControllerCommand, Rect

TIME_TRIAL = "time-trial"
VERSUS = "versus"

DRIVER_VIEW = Rect(0.0, 0.0, 1.0, 0.5)
MAP_VIEW = Rect(0.0, 0.5, 1.0, 1.0)
# Match Race de 2 jogadores, medido no frame real: P1 na metade de cima, P2 na de baixo, cada uma do mesmo tamanho da
# visão do piloto em 1 jogador.
VERSUS_VIEWPORTS = {1: Rect(0.0, 0.0, 1.0, 0.5), 2: Rect(0.0, 0.5, 1.0, 1.0)}


@dataclass(frozen=True, slots=True)
class SmkAction:
    steer: int
    throttle: str
    hop: bool = False
    item: bool = False

    def label(self) -> str:
        side = {-1: "esq", 0: "reto", 1: "dir"}[self.steer]
        extra = (" pulo" if self.hop else "") + (" item" if self.item else "")
        return f"{side} {self.throttle}{extra}"


def build_actions(drift: bool = False, items: bool = False) -> tuple[SmkAction, ...]:
    actions = [SmkAction(s, t) for s in (-1, 0, 1) for t in ("acelera", "solta", "freia")]
    if drift:
        actions += [SmkAction(s, "acelera", hop=True) for s in (-1, 1)]
    if items:
        actions.append(SmkAction(0, "acelera", item=True))
    return tuple(actions)


@dataclass(slots=True)
class SuperMarioKart:
    drift: bool = False
    items: bool = False
    versus_viewports: dict[int, Rect] = field(default_factory=dict)
    game_id: str = "smk"
    actions: tuple[SmkAction, ...] = field(init=False)

    def __post_init__(self) -> None:
        self.actions = build_actions(self.drift, self.items)

    @property
    def action_count(self) -> int:
        return len(self.actions)

    def decode_action(self, index: int, player: int) -> ControllerCommand:
        if not 0 <= index < len(self.actions):
            raise IndexError(f"ação {index} fora do espaço (0..{len(self.actions) - 1})")
        a = self.actions[index]
        buttons = {
            "B": a.throttle == "acelera",
            "Y": a.throttle == "freia",
            "Left": a.steer < 0,
            "Right": a.steer > 0,
            "R": a.hop,
            "A": a.item,
        }
        return ControllerCommand(player, buttons, {})

    def neutral(self, player: int) -> ControllerCommand:
        return ControllerCommand(player, dict.fromkeys(("B", "Y", "Left", "Right", "R", "A"), False), {})

    def viewport(self, mode: str, player: int) -> Rect:
        if mode == TIME_TRIAL:
            return DRIVER_VIEW
        if mode == VERSUS:
            if player not in self.versus_viewports:
                raise ValueError(f"viewport do P{player} no VS ainda não foi calibrada")
            return self.versus_viewports[player]
        raise ValueError(f"modo desconhecido: {mode}")
