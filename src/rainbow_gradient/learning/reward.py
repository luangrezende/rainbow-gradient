"""RewardOracle: transforma sinais privilegiados de progresso em recompensa auditável por termo.

Esses sinais existem só para avaliar e recompensar no treino; nunca entram na observação da policy.
Só o progresso novo (acima do máximo já alcançado) rende: ir e voltar, girar ou repetir checkpoint não paga.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from rainbow_gradient.core.contracts import RewardBreakdown


@dataclass(frozen=True, slots=True)
class RaceSignals:
    lap_progress: float
    """Fração da volta em [0, 1), medida pela fonte de progresso."""
    game_lap: int | None = None
    finished: bool = False
    fell: bool = False
    offroad: bool = False
    surface: int | None = None
    before_start: bool | None = None
    """Corrida ainda não começou segundo o jogo; None quando a fonte não sabe."""


@dataclass(frozen=True, slots=True)
class RewardWeights:
    progress: float = 100.0
    checkpoint: float = 1.0
    lap: float = 10.0
    finish: float = 50.0
    time: float = -0.01
    reverse: float = -50.0
    stall: float = -0.05
    fall: float = -5.0
    offroad: float = -0.15
    offroad_progress: float = 1.0
    """Fração do progresso paga com o kart fora da pista. Abaixo de 1, cortar caminho pela areia rende menos
    que o mesmo trecho pelo asfalto (o avanço é consumido, mas não pago)."""


@dataclass(slots=True)
class OracleConfig:
    weights: RewardWeights = field(default_factory=RewardWeights)
    checkpoints_per_lap: int = 16
    laps_to_finish: int = 3
    stall_steps: int = 60
    stuck_steps: int = 300
    max_step_delta: float = 0.05
    circling_window: int = 120
    circling_ratio: float = 4.0
    grid_behind_line: bool = True
    """Largada antes da linha (lap_progress >= 0.5 no reset): a primeira passagem não fecha volta."""


@dataclass(slots=True)
class OracleStep:
    reward: RewardBreakdown
    terminated: bool
    stuck: bool
    flags: set[str]


class RewardOracle:
    def __init__(self, config: OracleConfig | None = None) -> None:
        self.cfg = config or OracleConfig()
        self.reset(0.0)

    def reset(self, lap_progress: float, before_start: bool | None = None) -> None:
        """before_start: o jogo diz se a corrida ainda não começou (largada atrás da linha). Sem essa leitura, vale a
        heurística da posição; com largada no meio da pista, a primeira passagem pela linha fecha uma volta."""
        self._origin = lap_progress
        self._last = lap_progress
        self._odometer = 0.0
        self._best = 0.0
        self._since_best = 0
        self._window: deque[float] = deque(maxlen=self.cfg.circling_window)
        behind = before_start if before_start is not None else lap_progress >= 0.5
        self._skip_crossings = 1 if self.cfg.grid_behind_line and behind else 0
        self.laps = 0
        self.flag_counts: dict[str, int] = {}

    @property
    def best_progress(self) -> float:
        """Distância válida máxima desde o reset, em voltas."""
        return self._best

    def _position(self, distance: float) -> float:
        return self._origin + distance

    def _laps_at(self, distance: float) -> int:
        crossings = int(self._position(distance)) - int(self._origin)
        return max(0, crossings - self._skip_crossings)

    def _wrap_delta(self, now: float) -> float:
        d = now - self._last
        if d < -0.5:
            d += 1.0
        elif d > 0.5:
            d -= 1.0
        return d

    def step(self, s: RaceSignals) -> OracleStep:
        if not 0.0 <= s.lap_progress < 1.0:
            raise ValueError(f"lap_progress fora de [0, 1): {s.lap_progress}")
        w, cfg = self.cfg.weights, self.cfg
        flags: set[str] = set()
        d = self._wrap_delta(s.lap_progress)
        self._last = s.lap_progress
        if abs(d) > cfg.max_step_delta:
            flags.add("discontinuity")
            d = 0.0
        self._odometer += d
        self._window.append(d)

        terms = {"time": w.time}
        gained = self._odometer - self._best
        if gained > 0:
            n = cfg.checkpoints_per_lap
            cps_before = int(self._position(self._best) * n)
            laps_before = self._laps_at(self._best)
            self._best = self._odometer
            self._since_best = 0
            paid = w.offroad_progress if s.offroad else 1.0
            if paid > 0:
                terms["progress"] = w.progress * gained * paid
            cps = int(self._position(self._best) * n) - cps_before
            if cps and paid > 0:
                terms["checkpoint"] = w.checkpoint * cps * paid
            if paid < 1.0:
                flags.add("offroad_progress_withheld")
            new_laps = self._laps_at(self._best) - laps_before
            if new_laps:
                self.laps += new_laps
                terms["lap"] = w.lap * new_laps
        else:
            self._since_best += 1
        if d < 0:
            terms["reverse"] = w.reverse * -d
            flags.add("reverse")
        if self._since_best >= cfg.stall_steps:
            terms["stall"] = w.stall
            flags.add("stall")
        if s.fell:
            terms["fall"] = w.fall
            flags.add("fall")
        if s.offroad:
            terms["offroad"] = w.offroad
            flags.add("offroad")
        if s.game_lap is not None and s.game_lap != self.laps:
            flags.add("lap_mismatch")

        if len(self._window) == self._window.maxlen:
            travelled = sum(abs(x) for x in self._window)
            net = abs(sum(self._window))
            if travelled > 0.01 and travelled > cfg.circling_ratio * max(net, 1e-6):
                flags.add("circling")

        finished = s.finished or self.laps >= cfg.laps_to_finish
        if finished:
            terms["finish"] = w.finish
        for f in flags:
            self.flag_counts[f] = self.flag_counts.get(f, 0) + 1
        return OracleStep(RewardBreakdown(terms), finished, self._since_best >= cfg.stuck_steps, flags)
