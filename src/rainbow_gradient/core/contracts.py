from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

import numpy as np

CONTRACT_VERSION = 1


class EpisodeOutcome(StrEnum):
    FINISHED = "finished"
    TERMINATED = "terminated"
    TRUNCATED = "truncated"
    TIMEOUT = "timeout"
    EMULATOR_FAILURE = "emulator_failure"
    ABORTED = "aborted"


class ObservationProfile(StrEnum):
    PURE_VISION = "PureVision"
    VISION_HUD = "VisionHud"


@dataclass(frozen=True, slots=True)
class Rect:
    """Região normalizada (0..1) do frame, independente da resolução do core."""

    x0: float
    y0: float
    x1: float
    y1: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.x0 < self.x1 <= 1.0 and 0.0 <= self.y0 < self.y1 <= 1.0):
            raise ValueError(f"retângulo inválido: {self}")

    def to_pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        return (
            round(self.x0 * width),
            round(self.y0 * height),
            round(self.x1 * width),
            round(self.y1 * height),
        )

    def intersects(self, other: Rect) -> bool:
        return self.x0 < other.x1 and other.x0 < self.x1 and self.y0 < other.y1 and other.y0 < self.y1


FULL_FRAME = Rect(0.0, 0.0, 1.0, 1.0)


@dataclass(frozen=True, slots=True)
class ControllerCommand:
    """Estado de um controle num frame. Botões digitais são bool; eixos são inteiros do core."""

    player: int
    buttons: dict[str, bool] = field(default_factory=dict)
    axes: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.player < 1:
            raise ValueError("player começa em 1")


@dataclass(frozen=True, slots=True)
class Frame:
    """Frame bruto do core com a procedência necessária para alinhar observação e ação."""

    pixels: np.ndarray
    frame_id: int
    emu_frame: int
    lagged: bool
    captured_ns: int


@dataclass(frozen=True, slots=True)
class Observation:
    """O que a policy pode ver: somente pixels da própria viewport (e HUD no perfil VisionHud)."""

    pixels: np.ndarray
    frame_id: int
    emu_frame: int
    profile: ObservationProfile = ObservationProfile.PURE_VISION
    hud: np.ndarray | None = None


@dataclass(frozen=True, slots=True)
class RewardBreakdown:
    terms: dict[str, float]

    @property
    def total(self) -> float:
        return float(sum(self.terms.values()))


@dataclass(frozen=True, slots=True)
class Transition:
    frame_id: int
    action: int
    reward: RewardBreakdown
    next_frame_id: int
    terminated: bool
    truncated: bool


@dataclass(slots=True)
class EpisodeResult:
    outcome: EpisodeOutcome
    steps: int
    total_reward: float
    laps_completed: int = 0
    lap_frames: list[int] = field(default_factory=list)
    flags: dict[str, int] = field(default_factory=dict)


class Policy(Protocol):
    def act(self, observation: np.ndarray) -> int: ...


class GameAdapter(Protocol):
    """Liga o motor a um jogo: ações válidas, viewport por jogador e configuração do oráculo."""

    game_id: str

    @property
    def action_count(self) -> int: ...

    def decode_action(self, index: int, player: int) -> ControllerCommand: ...

    def neutral(self, player: int) -> ControllerCommand: ...

    def viewport(self, mode: str, player: int) -> Rect: ...
