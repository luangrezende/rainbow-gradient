"""Fonte de progresso para o RewardOracle por leitura somente-leitura da RAM do core.

Nenhum endereço vem embutido: o mapa exige `verified`, o SHA-1 da ROM em que foi verificado e a procedência.
Esses sinais alimentam só a recompensa e a avaliação; nunca a observação da policy.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from rainbow_gradient.learning.reward import RaceSignals


class MemoryReader(Protocol):
    def read_memory(self, domain: str, address: int, kind: str) -> float: ...


class UnverifiedMemoryMap(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Field:
    domain: str
    address: int
    kind: str


@dataclass(frozen=True, slots=True)
class MemoryMap:
    rom_sha1: str
    provenance: str
    lap_progress: Field
    lap_progress_scale: float
    lap: Field | None = None
    finished: Field | None = None
    lap_offset: int = 0
    """Valor bruto da volta antes de completar a primeira (o lap do sinal vira voltas completas)."""
    finished_lap_value: int | None = None
    """Quando não há campo próprio de fim de corrida: valor bruto da volta que significa terminou."""
    status: Field | None = None
    fall_values: tuple[int, ...] = field(default=())
    surface: Field | None = None
    offroad_values: tuple[int, ...] = field(default=())
    """Só os valores de chão verificados como fora da pista; desconhecidos não são punidos."""
    speed: Field | None = None

    @classmethod
    def load(cls, path: Path, rom_sha1: str) -> MemoryMap:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        if not raw.get("verified"):
            raise UnverifiedMemoryMap(f"{path.name}: mapa marcado como não verificado")
        if raw.get("rom_sha1", "").lower() != rom_sha1.lower():
            raise UnverifiedMemoryMap(f"{path.name}: verificado para outra ROM")
        if not raw.get("provenance"):
            raise UnverifiedMemoryMap(f"{path.name}: sem procedência")

        def field_of(key: str) -> Field | None:
            f = raw.get("fields", {}).get(key)
            return Field(f["domain"], int(f["address"]), f["kind"]) if f else None

        progress = field_of("lap_progress")
        if progress is None:
            raise UnverifiedMemoryMap(f"{path.name}: falta lap_progress")
        return cls(
            raw["rom_sha1"],
            raw["provenance"],
            progress,
            float(raw["lap_progress_scale"]),
            field_of("lap"),
            field_of("finished"),
            int(raw.get("lap_offset", 0)),
            raw.get("finished_lap_value"),
            field_of("status"),
            tuple(raw.get("fall_values", ())),
            field_of("surface"),
            tuple(raw.get("offroad_values", ())),
            field_of("speed"),
        )


class RamProgressSource:
    def __init__(self, memory_map: MemoryMap) -> None:
        self.map = memory_map

    def read(self, reader: MemoryReader) -> RaceSignals:
        m = self.map
        raw = reader.read_memory(m.lap_progress.domain, m.lap_progress.address, m.lap_progress.kind)
        frac = (raw / m.lap_progress_scale) % 1.0
        lap = None
        finished = False
        before_start = None
        if m.lap is not None:
            raw_lap = int(reader.read_memory(m.lap.domain, m.lap.address, m.lap.kind))
            lap = max(0, raw_lap - m.lap_offset)
            before_start = raw_lap < m.lap_offset
            if m.finished_lap_value is not None and raw_lap >= m.finished_lap_value:
                finished = True
        if m.finished is not None:
            finished = finished or bool(
                reader.read_memory(m.finished.domain, m.finished.address, m.finished.kind)
            )
        fell = False
        if m.status is not None and m.fall_values:
            fell = int(reader.read_memory(m.status.domain, m.status.address, m.status.kind)) in m.fall_values
        surface = None
        if m.surface is not None:
            surface = int(reader.read_memory(m.surface.domain, m.surface.address, m.surface.kind))
        return RaceSignals(
            lap_progress=frac,
            game_lap=lap,
            finished=finished,
            fell=fell,
            offroad=surface in m.offroad_values,
            surface=surface,
            before_start=before_start,
        )
