"""Desenha o controle do overlay em pixel art 16-bit e grava o SVG em src/snes_gym/live/overlay.html.

Cada botão é um <g data-b="..."> com duas camadas: .up (solto) e .dn (apertado, com halo). O overlay só alterna a
classe "on" no grupo.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path

W, H = 200, 88
LC, LR = (45, 43), 41
RC, RR = (155, 43), 41
WAIST = 7
RING_C, RING_R = (41, 42), 19
CROSS_REACH, CROSS_HALF = 13, 4
PLATE_C, PLATE_R = (155, 42), 37
FACE_R, TROUGH_R = 7.5, 9.5
FACE_DX, FACE_DY = 18, 14

BODY, BODY_HI, BODY_SH, BODY_EDGE = "#c6c6ca", "#d8d8dc", "#b2b2b8", "#9c9ca3"
SHOULDER, SHOULDER_HI = "#cfcfd3", "#e2e2e6"
GROOVE = "#a7a7ad"
PLATE, PLATE_TOP, PLATE_BOT = "#7a7a82", "#6a6a72", "#8b8b93"
TROUGH, TROUGH_TOP, TROUGH_BOT = "#95959d", "#85858d", "#a5a5ad"
LINE = "#18181c"
PAD, PAD_HI, PAD_SH, PAD_ARROW, PAD_DIMPLE = "#56565c", "#6c6c72", "#45454b", "#76767d", "#6a6a70"
PILL, PILL_HI, PILL_EDGE = "#6a6a70", "#828288", "#46464c"
INK, INK_PLATE = "#2a2a30", "#d6d6da"
LIT, LIT_HI, LIT_SH = "#f2c230", "#ffe680", "#b88a10"
HALO, HALO_MID, HALO_SOFT = "#ffe27a", "#f2c230", "#f2c23055"
LIT_ARM = "#8a6a10"
FACE = {
    "X": ("#0b3fae", "#3f6ad6", "#072a78", (PLATE_C[0], PLATE_C[1] - FACE_DY)),
    "A": ("#c4001c", "#e8404f", "#86000f", (PLATE_C[0] + FACE_DX, PLATE_C[1])),
    "B": ("#e0b220", "#f6d55a", "#a07c0c", (PLATE_C[0], PLATE_C[1] + FACE_DY)),
    "Y": ("#0a8a3c", "#3cb465", "#055f28", (PLATE_C[0] - FACE_DX, PLATE_C[1])),
}
LETTER_OFFSET = {"X": (12, -12), "A": (11, -12), "Y": (-11, 9), "B": (-12, 10)}
PILLS = {"Select": (82, 48), "Start": (105, 48)}
FINE = 2
LABEL_Y = 120
LOGO_Y = 16
EMBLEM_Y, EMBLEM_REACH, EMBLEM_TO_TEXT = 26, 10, 16

FONT = {
    "A": ["010", "101", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "I": ["111", "010", "010", "010", "111"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["10001", "11011", "10101", "10001", "10001"],
    "N": ["1001", "1101", "1011", "1001", "1001"],
    "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"],
    " ": ["00", "00", "00", "00", "00"],
    "-": ["000", "000", "111", "000", "000"],
    "d": ["001", "001", "011", "101", "011"],
    "e": ["000", "011", "111", "100", "011"],
    "i": ["1", "0", "1", "1", "1"],
    "n": ["000", "110", "101", "101", "101"],
    "o": ["000", "010", "101", "101", "010"],
    "t": ["010", "111", "010", "010", "011"],
}
FINE_FONT = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "-": ["000", "000", "000", "111", "000", "000", "000"],
}
EMBLEM = (
    ("#0a8a3c", (-6, 0)),
    ("#e0b220", (0, 4)),
    ("#c4001c", (6, 0)),
    ("#0b3fae", (0, -4)),
)
EMBLEM_R = 3.4

Px = tuple[int, int]
Layer = dict[Px, str]


def grid() -> list[Px]:
    return [(x, y) for y in range(H) for x in range(W)]


def disc(c: Px, r: float) -> set[Px]:
    return {(x, y) for x, y in grid() if (x - c[0]) ** 2 + (y - c[1]) ** 2 <= r * r}


def capsule(a: Px, b: Px, r: float) -> set[Px]:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    length = dx * dx + dy * dy
    pts = set()
    for x, y in grid():
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length))
        if (x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 <= r * r:
            pts.add((x, y))
    return pts


def text_width(value: str, font: dict[str, list[str]] = FONT) -> int:
    return sum(len(font[ch][0]) + 1 for ch in value) - 1


def text(origin: Px, value: str, font: dict[str, list[str]] = FONT) -> set[Px]:
    pts = set()
    x = origin[0]
    for ch in value:
        for dy, row in enumerate(font[ch]):
            for dx, bit in enumerate(row):
                if bit == "1":
                    pts.add((x + dx, origin[1] + dy))
        x += len(font[ch][0]) + 1
    return pts


def centered(value: str, cx: int, y: int, font: dict[str, list[str]] = FONT) -> set[Px]:
    return text((cx - text_width(value, font) // 2, y), value, font)


def body() -> set[Px]:
    def along(x: int) -> float:
        return (x - LC[0]) / (RC[0] - LC[0])

    def top(x: int) -> float:
        t = along(x)
        return (LC[1] - LR) * (1 - t) + (RC[1] - RR) * t

    def bottom(x: int) -> float:
        t = along(x)
        return (LC[1] + LR) * (1 - t) + (RC[1] + RR) * t - WAIST * math.sin(math.pi * t)

    mid = {(x, y) for x, y in grid() if LC[0] <= x <= RC[0] and top(x) <= y <= bottom(x)}
    return disc(LC, LR) | disc(RC, RR) | mid


def ring(mask: set[Px], diagonal: bool = True) -> set[Px]:
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1)] + ([(-1, -1), (1, -1), (-1, 1), (1, 1)] if diagonal else [])
    return {
        (x + dx, y + dy) for x, y in mask for dx, dy in steps if 0 <= x + dx < W and 0 <= y + dy < H
    } - mask


def convex(layer: Layer, mask: set[Px], fill: str, hi: str, sh: str) -> None:
    for x, y in mask:
        if (x, y - 1) not in mask or (x - 1, y) not in mask and (x, y - 2) not in mask:
            layer[(x, y)] = hi
        elif (x, y + 1) not in mask or (x + 1, y) not in mask:
            layer[(x, y)] = sh
        else:
            layer[(x, y)] = fill


def recess(layer: Layer, mask: set[Px], fill: str, top: str, bottom: str) -> None:
    for x, y in mask:
        if (x, y - 1) not in mask or (x, y - 2) not in mask and (x - 1, y) not in mask:
            layer[(x, y)] = top
        elif (x, y + 1) not in mask:
            layer[(x, y)] = bottom
        else:
            layer[(x, y)] = fill


def paint(layer: Layer, mask: set[Px], color: str) -> None:
    for p in mask:
        layer[p] = color


def shoulders(side: str) -> set[Px]:
    c, r = (LC, LR) if side == "L" else (RC, RR)
    region = disc(c, r + 2.5) - disc(c, r)
    top = c[1] - r + 8
    if side == "L":
        return {(x, y) for x, y in region if y <= top and c[0] - 30 <= x <= c[0] + 14}
    return {(x, y) for x, y in region if y <= top and c[0] - 14 <= x <= c[0] + 30}


def cross() -> tuple[set[Px], dict[str, set[Px]]]:
    cx, cy = RING_C
    reach, half = CROSS_REACH, CROSS_HALF
    vert = {(x, y) for x in range(cx - half, cx + half + 1) for y in range(cy - reach, cy + reach + 1)}
    horiz = {(x, y) for x in range(cx - reach, cx + reach + 1) for y in range(cy - half, cy + half + 1)}
    arms = {
        "Up": {(x, y) for x, y in vert if y < cy - half},
        "Down": {(x, y) for x, y in vert if y > cy + half},
        "Left": {(x, y) for x, y in horiz if x < cx - half},
        "Right": {(x, y) for x, y in horiz if x > cx + half},
    }
    return vert | horiz, arms


def arrow(name: str) -> set[Px]:
    cx, cy = RING_C
    tip = CROSS_REACH - 2
    tri = [(dx, dy) for dy in range(2) for dx in range(-dy, dy + 1)]
    if name == "Up":
        return {(cx + dx, cy - tip + dy) for dx, dy in tri}
    if name == "Down":
        return {(cx + dx, cy + tip - dy) for dx, dy in tri}
    if name == "Left":
        return {(cx - tip + dy, cy + dx) for dx, dy in tri}
    return {(cx + tip - dy, cy + dx) for dx, dy in tri}


def pill(c: Px) -> set[Px]:
    return capsule((c[0] - 3, c[1] + 3), (c[0] + 3, c[1] - 3), 3.0)


def halo(mask: set[Px], exclude: set[Px]) -> Layer:
    inner = ring(mask) - exclude
    mid = ring(mask | inner) - exclude - mask
    outer = ring(mask | inner | mid) - exclude - mask
    layer: Layer = {p: HALO_SOFT for p in outer}
    layer.update({p: HALO_MID for p in mid})
    layer.update({p: HALO for p in inner})
    return layer


def shifted(mask: set[Px], dy: int = 1) -> set[Px]:
    return {(x, y + dy) for x, y in mask}


def spaced(origin: Px, value: str, font: dict[str, list[str]], gap: int) -> set[Px]:
    pts = set()
    x = origin[0]
    for ch in value:
        for dy, row in enumerate(font[ch]):
            pts.update((x + dx, origin[1] + dy) for dx, bit in enumerate(row) if bit == "1")
        x += len(font[ch][0]) + gap
    return pts


def spaced_width(value: str, font: dict[str, list[str]], gap: int) -> int:
    return sum(len(font[ch][0]) + gap for ch in value) - gap


def bold_fine(mask: set[Px]) -> set[Px]:
    fine = {(FINE * x + i, FINE * y + j) for x, y in mask for i in range(FINE) for j in range(FINE)}
    return fine | {(x + 1, y) for x, y in fine}


def emblem(cx: int, cy: int) -> Layer:
    span = range(-12, 13)
    layer: Layer = {}
    for color, (ox, oy) in EMBLEM:
        dot = {
            (cx + x, cy + y)
            for x in span
            for y in span
            if (x - ox + 0.5) ** 2 + (y - oy + 0.5) ** 2 <= EMBLEM_R**2
        }
        for q in ring(dot, diagonal=False) & set(layer):
            del layer[q]
        paint(layer, dot, color)
    return layer


def fine_text() -> Layer:
    axis = FINE * sum(c[0] for c in PILLS.values()) // len(PILLS)
    brand, name = "Nintendo", "SNES-GYM"
    text_w = max(FINE * text_width(brand) + 1, spaced_width(name, FINE_FONT, 2))
    ex = axis - (EMBLEM_REACH + EMBLEM_TO_TEXT + text_w) // 2 + EMBLEM_REACH
    x0 = ex + EMBLEM_TO_TEXT
    x0 -= x0 % FINE
    layer = emblem(ex, EMBLEM_Y)
    paint(layer, bold_fine(text((x0 // FINE, LOGO_Y // FINE), brand)), INK)
    paint(layer, spaced((x0, LOGO_Y + 13), name, FINE_FONT, 2), INK)
    for name, (cx, _) in PILLS.items():
        label = name.upper()
        origin = (FINE * cx - spaced_width(label, FINE_FONT, 1) // 2, LABEL_Y)
        paint(layer, spaced(origin, label, FINE_FONT, 1), INK)
    return layer


def build() -> dict[str, Layer]:
    base: Layer = {}
    layers: dict[str, Layer] = {}
    b = body()

    for side in ("L", "R"):
        s = shoulders(side)
        up: Layer = {}
        convex(up, s, SHOULDER, SHOULDER_HI, SHOULDER)
        dn: Layer = halo(s, b)
        convex(dn, s, LIT, LIT_HI, LIT_SH)
        layers[f"{side}.up"], layers[f"{side}.dn"] = up, dn

    for x, y in b:
        if (x, y + 1) not in b or (x + 1, y) not in b and y > LC[1] or (x - 1, y) not in b and y > LC[1]:
            base[(x, y)] = BODY_EDGE
        elif (x, y - 1) not in b:
            base[(x, y)] = BODY_HI
        elif (x, y + 2) not in b:
            base[(x, y)] = BODY_SH
        else:
            base[(x, y)] = BODY

    paint(base, disc(RING_C, RING_R) - disc(RING_C, RING_R - 1), GROOVE)

    recess(base, disc(PLATE_C, PLATE_R) & b, PLATE, PLATE_TOP, PLATE_BOT)
    for pair in (("Y", "X"), ("B", "A")):
        trough = capsule(FACE[pair[0]][3], FACE[pair[1]][3], TROUGH_R)
        recess(base, trough, TROUGH, TROUGH_TOP, TROUGH_BOT)
    for name, (_, _, _, (fx, fy)) in FACE.items():
        dx, dy = LETTER_OFFSET[name]
        paint(base, centered(name, fx + dx, fy + dy - 2), INK_PLATE)

    cr, arms = cross()
    paint(base, ring(cr, diagonal=False), LINE)
    convex(base, cr, PAD, PAD_HI, PAD_SH)
    paint(base, disc(RING_C, 2.2), PAD_DIMPLE)
    for name, arm in arms.items():
        a = arrow(name)
        up = {p: PAD_ARROW for p in a}
        dn = halo(arm, cr | ring(cr, diagonal=False))
        paint(dn, arm, LIT_ARM)
        paint(dn, a, LIT_HI)
        layers[f"{name}.up"], layers[f"{name}.dn"] = up, dn

    for name, c in PILLS.items():
        p = pill(c)
        up = {q: PILL_EDGE for q in ring(p, diagonal=False)}
        convex(up, p, PILL, PILL_HI, PILL)
        dn = halo(p, set())
        paint(dn, ring(p, diagonal=False), PILL_EDGE)
        convex(dn, shifted(p), LIT, LIT_HI, LIT_SH)
        layers[f"{name}.up"], layers[f"{name}.dn"] = up, dn

    for name, (fill, hi, sh, c) in FACE.items():
        d = disc(c, FACE_R)
        up: Layer = {}
        convex(up, d, fill, hi, sh)
        dn = halo(d, set())
        moved = shifted(d)
        convex(dn, moved, hi, "#ffffff", fill)
        layers[f"{name}.up"], layers[f"{name}.dn"] = up, dn

    return {"base": base, **layers}


def svg_paths(layer: Layer) -> str:
    rows: dict[str, list[str]] = defaultdict(list)
    for x, y in sorted(layer, key=lambda q: (q[1], q[0])):
        if (x - 1, y) in layer and layer[(x - 1, y)] == layer[(x, y)]:
            continue
        end = x
        while (end + 1, y) in layer and layer[(end + 1, y)] == layer[(x, y)]:
            end += 1
        rows[layer[(x, y)]].append(f"M{x} {y}h{end + 1 - x}v1h{x - end - 1}z")
    return "".join(f'<path fill="{c}" d="{"".join(d)}"/>' for c, d in rows.items())


def render() -> str:
    layers = build()
    buttons = ["L", "R", "Up", "Down", "Left", "Right", "Select", "Start", "X", "A", "B", "Y"]
    back = "".join(
        f'<g data-b="{n}"><g class="up">{svg_paths(layers[n + ".up"])}</g>'
        f'<g class="dn">{svg_paths(layers[n + ".dn"])}</g></g>'
        for n in ("L", "R")
    )
    front = "".join(
        f'<g data-b="{n}"><g class="up">{svg_paths(layers[n + ".up"])}</g>'
        f'<g class="dn">{svg_paths(layers[n + ".dn"])}</g></g>'
        for n in buttons[2:]
    )
    return (
        f'<svg viewBox="0 0 {W} {H}" shape-rendering="crispEdges" role="img" '
        f'aria-label="Controle com os botões que a IA aperta">{back}{svg_paths(layers["base"])}'
        f'<g transform="scale({1 / FINE})">{svg_paths(fine_text())}</g>{front}</svg>'
    )


def main() -> None:
    live = Path(__file__).resolve().parents[1] / "src" / "snes_gym" / "live"
    block = re.compile(r"(<!-- pad:begin -->).*?(<!-- pad:end -->)", re.S)
    pad = render()
    for page in (live / "overlay.html", live / "pause.html"):
        html = page.read_text(encoding="utf-8")
        if not block.search(html):
            raise SystemExit(f"{page.name} sem os marcadores pad:begin/pad:end")
        page.write_text(
            block.sub(lambda m: m.group(1) + pad + m.group(2), html), encoding="utf-8", newline="\n"
        )
        print(f"controle gravado em {page}")


if __name__ == "__main__":
    main()
