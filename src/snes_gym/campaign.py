"""Campanha: fases em ordem, e a IA segue para a próxima assim que o Rival passa da atual.

A fronteira é a primeira fase que o Rival ainda não termina. As fases anteriores ficam com `review_share` das tentativas
(todas as largadas delas): a rede é uma só para todos os emuladores, e sem revisão esquece as fases já vencidas, que a
live joga de novo a cada derrota e o Rival precisa continuar passando. A largada de uma fase nova é gravada pelo próprio jogo: quem termina a fase anterior atravessa o
mapa com `between` e salva o começo da seguinte. Com `checkpoint_every`, quem avança na fase ainda não vencida grava
largadas no caminho (`checkpoints.json` guarda a fase e o progresso de cada uma), para o treino praticar o trecho
difícil sem refazer o começo a cada morte. Com `ahead_share`, as fases depois da fronteira que alguém já alcançou
(têm largada gravada) também entram no treino, para a live, que segue em frente quando passa, não chegar numa fase nunca
praticada."""

from __future__ import annotations

import itertools
import json
import math
import os
import shutil
import statistics
import threading
from collections import Counter, defaultdict
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from snes_gym import archive
from snes_gym.expr import Expr
from snes_gym.game import GameDefinition
from snes_gym.paths import runs_dir

if TYPE_CHECKING:
    from snes_gym.env import GameEnv

SURVIVE_STEPS = 90
SURVIVE_GAIN = 150.0
REGISTRY = "checkpoints.json"
_record = threading.Lock()
_recorders = itertools.count()
EVENT_GAP = 128.0
EVENTS_PER_TERM = 4
DEATHS = "deaths.json"
DEATHS_KEPT = 400
HOT_MIN = 30
HOT_PART = 0.25
HOT_STARTS = 2


def checkpoints(game: GameDefinition) -> dict[str, dict[str, float]]:
    """Largadas gravadas no caminho: nome -> {"level": índice da fase, "at": progresso desde o começo dela}."""
    try:
        raw = json.loads((game.states_dir / REGISTRY).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in raw.items() if isinstance(v, dict) and "level" in v and "at" in v}


def deaths(game: GameDefinition) -> list[dict[str, float]]:
    """As `DEATHS_KEPT` mortes mais novas do treino nas fases com largadas no caminho: fase, progresso e subida."""
    try:
        raw = json.loads((game.states_dir / DEATHS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    kept = raw.get("deaths", []) if isinstance(raw, dict) else []
    return [d for d in kept if isinstance(d, dict) and "level" in d and "at" in d]


def _cell(game: GameDefinition, at: float, up: float) -> tuple[int, int]:
    camp = game.campaign
    rung = math.floor(up / camp.checkpoint_climb_every) if camp.checkpoint_climb else 0
    return math.floor(at / camp.checkpoint_every), max(0, rung)


def hotspot(game: GameDefinition, level: int) -> tuple[float, float] | None:
    """Onde as mortes recentes da fase se juntam (progresso e subida medianos): o trecho de largada com ao menos
    `HOT_MIN` delas e `HOT_PART` das mortes da fase."""
    if game.campaign.checkpoint_every <= 0:
        return None
    here = [d for d in deaths(game) if int(d["level"]) == level]
    if len(here) < HOT_MIN:
        return None
    cell, count = Counter(_cell(game, d["at"], d.get("up", 0.0)) for d in here).most_common(1)[0]
    if count < max(HOT_MIN, HOT_PART * len(here)):
        return None
    spot = [d for d in here if _cell(game, d["at"], d.get("up", 0.0)) == cell]
    return statistics.median(d["at"] for d in spot), statistics.median(d.get("up", 0.0) for d in spot)


def _before_hotspot(game: GameDefinition, level: int) -> list[str]:
    """As `HOT_STARTS` largadas mais perto antes do ponto onde ela mais morre na fase e a ao menos `death_gap` dele, o
    começo dela incluído."""
    spot = hotspot(game, level)
    if spot is None:
        return []
    at, up = spot
    start = game.campaign.levels[level].states[0]
    behind = [(at + up, start)] if game.state_path(start).is_file() else []
    behind += [
        ((at - cp["at"]) + (up - cp.get("up", 0.0)), name)
        for name, cp in checkpoints(game).items()
        if int(cp["level"]) == level
        and "event" not in cp
        and cp["at"] <= at
        and cp.get("up", 0.0) <= up
        and game.state_path(name).is_file()
    ]
    far = [b for b in behind if b[0] >= game.campaign.death_gap]
    return [name for _, name in sorted(far)[:HOT_STARTS]]


def level_index(game: GameDefinition, state: str) -> int | None:
    found = game.campaign.level_of(state)
    if found is not None:
        return found
    cp = _start_info(game, state)
    return int(cp["level"]) if cp else None


def _start_info(game: GameDefinition, state: str) -> dict[str, float] | None:
    """Fase, progresso e subida de uma largada gravada no caminho ou do arquivo de células."""
    if state.startswith(archive.FOLDER + "/"):
        return archive.archive_for(game).start(state)
    return checkpoints(game).get(state)


def phase_lengths(game: GameDefinition) -> dict[int, float]:
    """Distância de chegada de cada fase (1, 2, …; 0 sem campanha): a mediana das tentativas de treino que saíram do
    começo da fase e a terminaram. Sem nenhuma, vale a de quem terminou saindo de uma largada gravada no caminho,
    somada ao progresso dela. Fase que ninguém terminou ainda fica de fora."""
    levels = game.campaign.levels
    if levels:
        firsts = {Path(lv.states[0]).stem: i + 1 for i, lv in enumerate(levels)}
    else:
        firsts = {Path(s).stem: 0 for s in game.start_states[:1]}
    midway = {
        Path(name).stem: (int(cp["level"]) + 1, float(cp["at"]) + float(cp.get("up", 0.0)))
        for name, cp in checkpoints(game).items()
    }
    arrivals: dict[int, list[float]] = defaultdict(list)
    fallback: dict[int, list[float]] = defaultdict(list)
    for path in runs_dir().glob(f"{game.id}-*/episodes.jsonl"):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if '"finished"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("outcome") != "finished":
                continue
            start = str(row.get("start", ""))
            progress = float(row.get("progress", 0.0))
            if start in firsts:
                arrivals[firsts[start]].append(progress)
            elif start in midway:
                level, base = midway[start]
                fallback[level].append(base + progress)
    found = {**fallback, **arrivals}
    return {at: statistics.median(values) for at, values in found.items()}


def level_lengths(game: GameDefinition) -> dict[int, float]:
    """Comprimento de cada fase para mostrar em %: o medido em phase_lengths; fase que ninguém terminou usa a média das
    medidas ou, se uma tentativa saída do começo dela (desde `measured_since`) já foi além disso, o ponto mais distante."""
    known = phase_lengths(game)
    levels = game.campaign.levels
    if not levels or not known:
        return known
    guess = statistics.mean(known.values())
    missing = {Path(lv.states[0]).stem: i + 1 for i, lv in enumerate(levels) if i + 1 not in known}
    furthest = _furthest_from_start(game, missing)
    return {**{at: max(guess, furthest.get(at, 0.0)) for at in missing.values()}, **known}


def _furthest_from_start(game: GameDefinition, firsts: dict[str, int]) -> dict[int, float]:
    marks = {f'"{name}"': at for name, at in firsts.items()}
    since = game.campaign.measured_since
    furthest: dict[int, float] = {}
    if not marks:
        return furthest
    for path in runs_dir().glob(f"{game.id}-*/episodes.jsonl"):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if not any(mark in line for mark in marks):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            at = firsts.get(str(row.get("start", "")))
            if at is not None and float(row.get("t", since)) >= since:
                furthest[at] = max(furthest.get(at, 0.0), float(row.get("progress", 0.0)))
    return furthest


def position_reader(game: GameDefinition) -> Callable[[dict[str, Any]], float | None] | None:
    """Até onde no jogo chegou uma tentativa que saiu do começo de uma fase, em fases: 2.4 é 40% da terceira. As que
    saíram de largada no caminho dão None: o progresso gravado nelas soma idas e voltas e não é posição. Fase de
    tamanho ainda desconhecido usa a estimativa de level_lengths. None sem campanha ou sem nenhum tamanho."""
    levels = game.campaign.levels
    lengths = level_lengths(game)
    if not levels or not lengths:
        return None
    firsts = {Path(lv.states[0]).stem: i for i, lv in enumerate(levels)}

    def read(row: dict[str, Any]) -> float | None:
        level = firsts.get(str(row.get("start", "")))
        if level is None:
            return None
        if row.get("outcome") == "finished":
            return level + 1.0
        return level + min(0.99, float(row.get("progress", 0.0)) / lengths[level + 1])

    return read


def levels_passed(game: GameDefinition) -> int:
    from snes_gym.training.rival import current

    champ = current(game)
    return int((champ or {}).get("metrics", {}).get("levels", 0))


def frontier(game: GameDefinition, passed: int | None = None) -> int:
    """Índice da fase em treino: a primeira que o Rival não termina e já tem largada gravada; com `advance` "reached",
    a mais adiantada que já tem largada, porque alguém terminou a anterior."""
    levels = game.campaign.levels
    if passed is None:
        passed = len(levels) if game.campaign.advance == "reached" else levels_passed(game)
    target = min(passed, len(levels) - 1)
    while target > 0 and not game.state_path(levels[target].states[0]).is_file():
        target -= 1
    return target


def level_after_loss(game: GameDefinition, level: int) -> int:
    """A live nunca volta de fase: perdeu, repete a fase em que está, ou pula para a que o treino já alcançou."""
    return max(level, frontier(game))


def training_pool(game: GameDefinition, passed: int | None = None) -> list[str]:
    levels = game.campaign.levels
    if not levels:
        return list(game.start_states)
    at = frontier(game, passed)
    current = _blend(_level_pool(game, at), _furthest(game, at), game.campaign.focus_share)
    current = _blend(current, _found(game, at), game.campaign.event_share)
    current = _blend(current, _before_hotspot(game, at), game.campaign.death_share)
    current = _blend(current, _ahead(game, at), game.campaign.ahead_share)
    return _blend(current, _earlier(game, at), game.campaign.review_share)


def _ahead(game: GameDefinition, at: int) -> list[str]:
    levels = game.campaign.levels
    return [
        s
        for i in range(at + 1, len(levels))
        if game.state_path(levels[i].states[0]).is_file()
        for s in _level_pool(game, i)
    ]


def _earlier(game: GameDefinition, at: int) -> list[str]:
    return [s for lv in game.campaign.levels[:at] for s in lv.states if game.state_path(s).is_file()]


def role_pool(game: GameDefinition, role: str, passed: int | None = None) -> tuple[str, list[str]]:
    """Largadas do papel de um emulador (`campaign.roles`) e o papel que valeu: sem largada para ele, `mix`."""
    if game.campaign.levels and role != "mix":
        at = frontier(game, passed)
        start = game.campaign.levels[at].states[0]
        pick: dict[str, Callable[[], list[str]]] = {
            "start": lambda: [start] if game.state_path(start).is_file() else [],
            "hotspot": lambda: _before_hotspot(game, at),
            "found": lambda: _found(game, at),
            "furthest": lambda: _furthest(game, at),
            "explore": lambda: _furthest(game, at),
            "archive": lambda: _from_archive(game, at),
            "review": lambda: _earlier(game, at),
            "ahead": lambda: _ahead(game, at),
        }
        pool = pick[role]()
        if pool:
            return role, pool
    return "mix", training_pool(game, passed)


class RoleStarts:
    """`pool_fn` do emulador `index`: o papel (ou a personalidade, que traz o papel dela) sai de `campaign.roles` a
    cada largada, então trocar no game.json vale sem reiniciar. `role_now` é o papel que valeu e `persona_now` a
    personalidade da tentativa (None sem personalidade)."""

    def __init__(self, game: GameDefinition, index: int) -> None:
        self.game, self.index = game, index
        self.persona_now = self.game.persona(self.entry)
        self.role_now = self.persona_now.role if self.persona_now else self.entry

    @property
    def entry(self) -> str:
        roles = self.game.campaign.roles or ("mix",)
        return roles[self.index % len(roles)]

    @property
    def role(self) -> str:
        persona = self.game.persona(self.entry)
        return persona.role if persona else self.entry

    def __call__(self) -> list[str]:
        self.persona_now = self.game.persona(self.entry)
        self.role_now, pool = role_pool(self.game, self.role)
        return pool

    @property
    def patient(self) -> bool:
        """Explorador: a tentativa não termina por ficar sem avançar."""
        return self.role_now == "explore"

    @property
    def badge(self) -> dict[str, str] | None:
        """O que a tela mostra do emulador com personalidade."""
        p = self.persona_now
        return {"id": p.id, "label": p.label, "color": p.color} if p else None


def _from_archive(game: GameDefinition, level: int) -> list[str]:
    if not game.campaign.archive_term:
        return []
    name = archive.archive_for(game).pick(level, game.campaign.archive_back)
    return [name] if name else []


def _level_pool(game: GameDefinition, level: int) -> list[str]:
    pool = [s for s in game.campaign.levels[level].states if game.state_path(s).is_file()]
    pool += [
        name
        for name, cp in sorted(checkpoints(game).items(), key=lambda kv: kv[1]["at"])
        if int(cp["level"]) == level and "event" not in cp and game.state_path(name).is_file()
    ]
    return _with_start_share(pool, game.campaign.levels[level].states[0], game.campaign.start_share)


def _furthest(game: GameDefinition, level: int) -> list[str]:
    """As `focus_count` largadas gravadas mais adiantadas da fase: mais longe em x, e no mesmo x, mais alto."""
    here = [
        (float(cp["at"]), float(cp.get("up", 0.0)), name)
        for name, cp in checkpoints(game).items()
        if int(cp["level"]) == level and "event" not in cp and game.state_path(name).is_file()
    ]
    return [name for _, _, name in sorted(here, reverse=True)[: game.campaign.focus_count]]


def _found(game: GameDefinition, level: int) -> list[str]:
    """Largadas gravadas pouco antes de um achado (`event_terms`) nesta fase, de qualquer emulador."""
    return sorted(
        name
        for name, cp in checkpoints(game).items()
        if int(cp["level"]) == level and "event" in cp and game.state_path(name).is_file()
    )


def _blend(main: list[str], extra: list[str], share: float) -> list[str]:
    """`main` e `extra` repetidos para `extra` ocupar a fração `share` dos sorteios."""
    if share <= 0 or not extra or not main:
        return main
    part = Fraction(share).limit_denominator(20)
    main_copies = (part.denominator - part.numerator) * len(extra)
    extra_copies = part.numerator * len(main)
    common = math.gcd(main_copies, extra_copies)
    return main * (main_copies // common) + extra * (extra_copies // common)


def _with_start_share(pool: list[str], start: str, share: float) -> list[str]:
    others = [s for s in pool if s != start]
    if share <= 0 or start not in pool or not others:
        return pool
    copies = max(1, round(share * len(others) / (1 - share)))
    return [start] * copies + others


def enter_next(env: GameEnv, level: int) -> None:
    """Do fim de uma fase até o começo da fase `level`, pelo caminho próprio dela ou pelo `between` comum."""
    camp = env.game.campaign
    for press in camp.levels[level].enter or camp.between:
        env.press(press.buttons, press.steps)


Log = Callable[[dict[str, Any]], None]


def record_next_level(env: GameEnv, log: Log | None = None) -> Path | None:
    """Chamado ao terminar uma fase: se a seguinte ainda não tem largada, entra nela pelo mapa e grava o começo."""
    game = env.game
    level = level_index(game, env.start_state)
    if level is None or level + 1 >= len(game.campaign.levels):
        return None
    target = game.state_path(game.campaign.levels[level + 1].states[0])
    with _record:
        if target.is_file():
            return None
        enter_next(env, level + 1)
        staged = target.with_name(f"{target.stem}-gravando{target.suffix}")
        env.link.save_state(str(staged))
        if _same_start(env, game.state_path(game.campaign.levels[level].states[0]), staged):
            staged.unlink(missing_ok=True)
            if log is not None:
                log(
                    {
                        "event": "next_level",
                        "result": "same_level",
                        "from": env.start_state,
                        "level": level + 1,
                    }
                )
            return None
        moved = _moved(env)
        if moved is not None and moved <= 0:
            staged.unlink(missing_ok=True)
            if log is not None:
                log(
                    {
                        "event": "next_level",
                        "result": "rejected",
                        "from": env.start_state,
                        "level": level + 1,
                        "moved": moved,
                    }
                )
            return None
        os.replace(staged, target)
    if log is not None:
        extra = {} if moved is None else {"moved": moved}
        log(
            {
                "event": "next_level",
                "from": env.start_state,
                "level": level + 1,
                "state": target.name,
                **extra,
            }
        )
    return target


def _same_start(env: GameEnv, finished: Path, entered: Path) -> bool:
    """O caminho do mapa pode voltar para a fase que acabou (o cursor fica nela): a entrada larga no mesmo ponto
    do começo dela. Deixa o emulador de novo na entrada gravada."""
    here = env.engine.progress_of(env.signals.read(env.link))
    if here is None or not finished.is_file():
        return False
    env.link.load_state(str(finished))
    there = env.engine.progress_of(env.signals.read(env.link))
    env.link.load_state(str(entered))
    return there is not None and abs(here - there) < 1


def _moved(env: GameEnv) -> float | None:
    """Quanto o progresso andou com `enter_check` depois de entrar; None sem conferência configurada."""
    if not env.game.campaign.enter_check:
        return None
    before = env.engine.progress_of(env.signals.read(env.link))
    if before is None:
        return None
    for press in env.game.campaign.enter_check:
        env.press(press.buttons, press.steps)
    after = env.engine.progress_of(env.signals.read(env.link))
    return round(float(after or 0.0) - before, 2)


class CheckpointRecorder:
    """Um por emulador do treino: ao entrar num trecho de `checkpoint_every` (e, com `checkpoint_climb`, de subida)
    ainda sem largada na fase não vencida, grava o estado e só o publica se depois dele a IA avançar ou subir
    `SURVIVE_GAIN`, sobreviver `SURVIVE_STEPS` passos ou terminar a fase. O jogo só desconta a vida no fim da animação
    de morte: largada gravada com o Kong já morrendo não avança."""

    def __init__(self, game: GameDefinition, log: Log | None = None) -> None:
        self.game = game
        self.log = log
        self._level: int | None = None
        self._base = 0.0
        self._base_up = 0.0
        self._taken: set[tuple[int, int]] = set()
        self._pending: tuple[float, float, Path, int] | None = None
        self._start_state = ""
        buffer = game.states_dir / "_achados"
        self._slots = [buffer / f"{next(_recorders)}-{i}.State" for i in range(2)]
        self._saved: list[tuple[int, float, float] | None] = [None, None]
        self._next_slot = 0
        self._cell_slot = buffer / f"{next(_recorders)}-celula.State"
        self._cell_pending: tuple[tuple[int, ...], float, float, int] | None = None
        self._cells_here: set[tuple[int, ...]] = set()
        self._cell_at: tuple[str, float, tuple[Expr, ...]] = ("", 0.0, ())

    def __call__(self, env: GameEnv, info: dict) -> None:
        if self.game.campaign.checkpoint_every <= 0:
            return
        if env.steps == 1:
            self._start(env)
        if self._level is None:
            return
        done = "outcome" in info
        at = self._base + float(info["progress"]) - float(info.get("up", 0.0))
        up = self._up(env)
        if info.get("outcome") == "failed":
            self._remember_death(at, up)
        if self.game.campaign.event_terms:
            self._watch_events(env, info, at, up)
        if self.game.campaign.archive_term:
            self._watch_cells(env, info, at, up)
        if self._pending is not None:
            was_at, was_up, staged, at_step = self._pending
            gained = (at - was_at) + (up - was_up)
            if (
                gained >= SURVIVE_GAIN
                or env.steps - at_step >= SURVIVE_STEPS
                or info.get("outcome") == "finished"
            ):
                self._publish(was_at, was_up, staged)
            elif done:
                staged.unlink(missing_ok=True)
                self._pending = None
                self._note("died", was_at, env.steps - at_step)
            return
        if done:
            return
        key = self._key(at, up)
        if key != (0, 0) and key not in self._taken:
            final = self._name(at, up)
            staged = final.with_name(f"{final.stem}-gravando.State")
            env.link.save_state(str(staged))
            self._pending = (at, up, staged, env.steps)

    def _watch_events(self, env: GameEnv, info: dict, at: float, up: float) -> None:
        """Guarda o estado a cada `event_lead` passos (dois, alternando) e, quando uma recompensa de `event_terms` paga,
        publica o guardado ao menos meio `event_lead` antes dela: os outros emuladores praticam o que este achou."""
        camp = self.game.campaign
        terms = info.get("reward_terms", {})
        found = next((t for t in camp.event_terms if terms.get(t, 0.0) > 0), None)
        if found is not None:
            ready = [s for s in self._saved if s is not None and env.steps - s[0] >= camp.event_lead // 2]
            if ready:
                step, was_at, was_up = max(ready)
                self._publish_event(
                    found, self._slots[self._saved.index((step, was_at, was_up))], was_at, was_up
                )
        if "outcome" in info:
            return
        last = max((s[0] for s in self._saved if s is not None), default=0)
        if env.steps - last >= camp.event_lead or last == 0:
            slot = self._slots[self._next_slot]
            slot.parent.mkdir(parents=True, exist_ok=True)
            env.link.save_state(str(slot))
            self._saved[self._next_slot] = (env.steps, at, up)
            self._next_slot ^= 1

    def _watch_cells(self, env: GameEnv, info: dict, at: float, up: float) -> None:
        """Grava o estado ao entrar numa célula que o arquivo ainda quer e o publica se ela sobreviver `SURVIVE` passos
        (ou terminar a fase): estado gravado com o Kong já morrendo não serve de largada."""
        assert self._level is not None
        camp = self.game.campaign
        cells = archive.archive_for(self.game)
        if self._cell_pending is not None:
            cell, was_at, was_up, at_step = self._cell_pending
            outcome = info.get("outcome")
            if outcome == "finished" or (outcome != "failed" and env.steps - at_step >= archive.SURVIVE):
                self._cell_pending = None
                first = Path(camp.levels[self._level].states[0]).stem
                cells.add(self._level, cell, was_at, was_up, self._cell_slot, camp.archive_variants, first)
            elif outcome is not None:
                self._cell_pending = None
        if "outcome" in info:
            return
        every, exprs = self._cell_shape()
        cell = tuple(math.floor(e(info["signals"]) / every) for e in exprs)
        if cell in self._cells_here:
            return
        self._cells_here.add(cell)
        cells.seen(self._level, cell)
        if self._cell_pending is None and cells.wants(self._level, cell, camp.archive_variants):
            self._cell_slot.parent.mkdir(parents=True, exist_ok=True)
            env.link.save_state(str(self._cell_slot))
            self._cell_pending = (cell, at, up, env.steps)

    def _cell_shape(self) -> tuple[float, tuple[Expr, ...]]:
        term_id = self.game.campaign.archive_term
        if self._cell_at[0] != term_id:
            term = next(t for t in self.game.rewards if t.id == term_id)
            self._cell_at = (term_id, term.every, tuple(Expr(a) for a in term.at))
        return self._cell_at[1], self._cell_at[2]

    def _publish_event(self, term: str, slot: Path, at: float, up: float) -> None:
        """Até `EVENTS_PER_TERM` por recompensa e fase, a mais de `EVENT_GAP` umas das outras."""
        from snes_gym.game import write_json_atomic

        assert self._level is not None
        with _record:
            known = checkpoints(self.game)
            same = [
                cp for cp in known.values() if int(cp["level"]) == self._level and cp.get("event") == term
            ]
            near = any(abs(cp["at"] - at) + abs(cp.get("up", 0.0) - up) < EVENT_GAP for cp in same)
            if near or len(same) >= EVENTS_PER_TERM or not slot.is_file():
                return
            first = Path(self.game.campaign.levels[self._level].states[0]).stem
            final = self.game.state_path(f"{first}-achado-{term}-{int(at)}-up{int(up)}.State")
            shutil.copyfile(slot, final)
            known[final.name] = {"level": self._level, "at": at, "up": round(up, 1), "event": term}
            write_json_atomic(self.game.states_dir / REGISTRY, known)
        if self.log is not None:
            self.log(
                {
                    "event": "found",
                    "term": term,
                    "level": self._level,
                    "at": round(at, 1),
                    "state": final.name,
                }
            )

    def _remember_death(self, at: float, up: float) -> None:
        from snes_gym.game import write_json_atomic

        with _record:
            kept = deaths(self.game)[-(DEATHS_KEPT - 1) :]
            kept.append({"level": self._level, "at": round(at, 1), "up": round(up, 1)})
            write_json_atomic(self.game.states_dir / DEATHS, {"deaths": kept})

    def _key(self, at: float, up: float) -> tuple[int, int]:
        return _cell(self.game, at, up)

    def _up(self, env: GameEnv) -> float:
        climb = self.game.campaign.checkpoint_climb
        return self._base_up + env.engine.record_best(climb) if climb else 0.0

    def _start(self, env: GameEnv) -> None:
        if self._pending is not None:
            self._pending[2].unlink(missing_ok=True)
            self._pending = None
        self._start_state = env.start_state
        self._saved = [None, None]
        self._cell_pending = None
        self._cells_here = set()
        level = level_index(self.game, env.start_state)
        if level is None or level < levels_passed(self.game):
            self._level = None
            return
        known = checkpoints(self.game)
        self._level = level
        here = _start_info(self.game, env.start_state) or {}
        self._base = float(here.get("at", 0.0))
        self._base_up = float(here.get("up", 0.0))
        self._taken = {
            self._key(cp["at"], cp.get("up", 0.0))
            for cp in known.values()
            if int(cp["level"]) == level and "event" not in cp
        }

    def _name(self, at: float, up: float) -> Path:
        assert self._level is not None
        first = Path(self.game.campaign.levels[self._level].states[0]).stem
        climb = f"-up{int(up)}" if self._key(at, up)[1] >= 1 else ""
        return self.game.state_path(f"{first}-auto{int(at)}{climb}.State")

    def _publish(self, at: float, up: float, staged: Path) -> None:
        """Um por trecho: outro emulador pode ter gravado o mesmo trecho enquanto este esperava."""
        from snes_gym.game import write_json_atomic

        self._pending = None
        key = self._key(at, up)
        with _record:
            known = checkpoints(self.game)
            here = [
                self._key(cp["at"], cp.get("up", 0.0))
                for cp in known.values()
                if int(cp["level"]) == self._level and "event" not in cp
            ]
            if key in here or not staged.is_file():
                staged.unlink(missing_ok=True)
                result = "duplicate"
            else:
                final = self._name(at, up)
                os.replace(staged, final)
                entry: dict[str, float] = {"level": self._level, "at": at}
                if self.game.campaign.checkpoint_climb:
                    entry["up"] = round(up, 1)
                known[final.name] = entry
                write_json_atomic(self.game.states_dir / REGISTRY, known)
                result = "published"
            self._taken |= {key, *here}
        self._note(result, at)

    def _note(self, result: str, at: float, survived: int | None = None) -> None:
        if self.log is None:
            return
        event: dict[str, Any] = {
            "event": "checkpoint",
            "result": result,
            "level": self._level,
            "at": round(at, 1),
            "from": self._start_state,
        }
        if survived is not None:
            event["survived_steps"] = survived
        self.log(event)
