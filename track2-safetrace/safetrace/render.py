"""Render a Plant to a P&ID-style PNG with Pillow, and report the drawn geometry.

The renderer owns pixel geometry. It returns a layout report (symbol boxes, label boxes,
pipe segments, dropped decorative labels) that the drawing validator checks.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from safetrace.model import Node, Plant

CELL = 92
MARGIN = 80
TOP = 70
ROWS = (-2, 3)          # grid rows used by the generator
LEGEND_H = 170
INK = (0, 0, 0)
PAPER = (255, 255, 255)

Rect = tuple[float, float, float, float]


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


TAG_FONT, SMALL_FONT, TITLE_FONT = _font(15), _font(11), _font(18)


@dataclass
class Layout:
    width: int
    height: int
    symbols: dict[str, Rect] = field(default_factory=dict)
    labels: dict[str, Rect] = field(default_factory=dict)       # node tag labels
    extra_labels: list[Rect] = field(default_factory=list)      # fluid text, line numbers
    pipes: list[tuple[str, tuple[float, float, float, float]]] = field(default_factory=list)
    line_labels_drawn: list[str] = field(default_factory=list)
    line_labels_dropped: list[str] = field(default_factory=list)
    reserved: list[Rect] = field(default_factory=list)          # legend and title block


def _overlap(a: Rect, b: Rect, pad: float = 0) -> bool:
    return a[0] < b[2] + pad and b[0] < a[2] + pad and a[1] < b[3] + pad and b[1] < a[3] + pad


def _seg_rect(x1, y1, x2, y2, pad=2.0) -> Rect:
    return (min(x1, x2) - pad, min(y1, y2) - pad, max(x1, x2) + pad, max(y1, y2) + pad)


class Renderer:
    def __init__(self, plant: Plant):
        self.p = plant
        cols = [n.col for n in plant.nodes.values()]
        self.min_col, max_col = min(cols), max(cols)
        width = MARGIN * 2 + (max_col - self.min_col) * CELL
        width = max(width, 1100)
        height = TOP + (ROWS[1] - ROWS[0]) * CELL + 100 + LEGEND_H  # room for the largest symbol on the last row
        self.img = Image.new("RGB", (width, height), PAPER)
        self.d = ImageDraw.Draw(self.img)
        self.lay = Layout(width, height)

    def xy(self, col: int, row: int) -> tuple[float, float]:
        return MARGIN + (col - self.min_col) * CELL, TOP + 30 + (row - ROWS[0]) * CELL

    # --- symbols ----------------------------------------------------------
    def _rot(self, n: Node, pts):
        x, y = self.xy(n.col, n.row)
        if n.orient == "v":
            return [(x + dy, y + dx) for dx, dy in pts]
        return [(x + dx, y + dy) for dx, dy in pts]

    def valve(self, n: Node) -> Rect:
        x, y = self.xy(n.col, n.row)
        fill = INK if n.state == "closed" else PAPER
        if n.kind == "check":
            self.d.polygon(self._rot(n, [(-12, -9), (-12, 9), (8, 0)]), fill=PAPER, outline=INK, width=2)
            self.d.line(self._rot(n, [(8, -10), (8, 10)]), fill=INK, width=3)
            return (x - 14, y - 14, x + 14, y + 14)
        left = [(-15, -10), (-15, 10), (0, 0)]
        right = [(15, -10), (15, 10), (0, 0)]
        for tri in (left, right):
            self.d.polygon(self._rot(n, tri), fill=fill, outline=INK, width=2)
        if n.kind == "globe":
            self.d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=PAPER if n.state == "closed" else INK)
        elif n.kind == "ball":
            self.d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=fill, outline=PAPER if n.state == "closed" else INK,
                           width=2)
        elif n.kind == "control":
            self.d.line((x, y, x, y - 18), fill=INK, width=2)
            self.d.pieslice((x - 12, y - 30, x + 12, y - 6), 180, 360, fill=PAPER, outline=INK, width=2)
            self.d.line((x - 12, y - 18, x + 12, y - 18), fill=INK, width=2)
            return (x - 16, y - 31, x + 16, y + 12)
        return (x - 16, y - 12, x + 16, y + 12)

    def equipment(self, n: Node) -> Rect:
        x, y = self.xy(n.col, n.row)
        k = n.kind
        if k in ("pump", "compressor"):
            r = 24
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=PAPER, outline=INK, width=3)
            if k == "pump":
                self.d.polygon([(x - 14, y + 20), (x + 14, y + 20), (x + 20, y + 34), (x - 20, y + 34)],
                               outline=INK, width=2)
                self.d.line((x, y - r, x + r, y - r), fill=INK, width=3)
                return (x - r - 2, y - r - 2, x + r + 2, y + 36)
            self.d.line((x - 18, y - 14, x + 18, y - 6), fill=INK, width=2)
            self.d.line((x - 18, y + 14, x + 18, y + 6), fill=INK, width=2)
            return (x - r - 2, y - r - 2, x + r + 2, y + r + 2)
        if k == "exchanger":
            r = 26
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=PAPER, outline=INK, width=3)
            pts = [(x - r, y), (x - 14, y - 12), (x - 4, y + 12), (x + 6, y - 12), (x + 16, y + 12), (x + r, y)]
            self.d.line(pts, fill=INK, width=2)
            return (x - r - 2, y - r - 2, x + r + 2, y + r + 2)
        if k == "vessel":
            self.d.rounded_rectangle((x - 22, y - 40, x + 22, y + 40), radius=20, fill=PAPER, outline=INK, width=3)
            return (x - 24, y - 42, x + 24, y + 42)
        if k == "filter":
            self.d.rectangle((x - 22, y - 26, x + 22, y + 26), fill=PAPER, outline=INK, width=3)
            for i in range(-20, 21, 8):
                self.d.line((x - 20, y + i, x - 20 + 6, y + i), fill=INK, width=1)
            self.d.line((x - 22, y + 26, x + 22, y - 26), fill=INK, width=2)
            return (x - 24, y - 28, x + 24, y + 28)
        if k == "tank":
            self.d.rectangle((x - 28, y - 22, x + 28, y + 30), fill=PAPER, outline=INK, width=3)
            self.d.arc((x - 28, y - 36, x + 28, y - 8), 180, 360, fill=INK, width=3)
            return (x - 30, y - 38, x + 30, y + 32)
        if k == "header":
            pts = [(x - 34, y - 14), (x + 22, y - 14), (x + 36, y), (x + 22, y + 14), (x - 34, y + 14)]
            if n.col < 0:
                pts = [(2 * x - px, py) for px, py in pts]
            self.d.polygon(pts, fill=PAPER, outline=INK, width=2)
            return (x - 38, y - 16, x + 38, y + 16)
        raise ValueError(k)

    def terminal(self, n: Node) -> Rect:
        x, y = self.xy(n.col, n.row)
        if n.kind == "drain":
            self.d.polygon([(x - 12, y - 8), (x + 12, y - 8), (x, y + 8)], fill=PAPER, outline=INK, width=2)
            return (x - 14, y - 10, x + 14, y + 10)
        self.d.arc((x - 10, y - 10, x + 10, y + 10), 180, 360, fill=INK, width=2)
        self.d.line((x + 10, y, x + 10, y + 8), fill=INK, width=2)
        return (x - 12, y - 12, x + 12, y + 10)

    # --- labels -----------------------------------------------------------
    def _free(self, rect: Rect, own: str | None = None) -> bool:
        lay = self.lay
        if rect[0] < 4 or rect[1] < 4 or rect[2] > lay.width - 4 or rect[3] > lay.height - 4:
            return False
        for nid, r in lay.symbols.items():
            if _overlap(rect, r, 2):
                return False
        for r in [*lay.labels.values(), *lay.extra_labels, *lay.reserved]:
            if _overlap(rect, r, 3):
                return False
        return not any(_overlap(rect, r) for _, r in lay.pipes)

    def _text_rect(self, text: str, font, cx: float, cy: float) -> Rect:
        l, t, r, b = self.d.textbbox((0, 0), text, font=font)
        w, h = r - l, b - t
        return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)

    def _draw_text(self, text: str, font, rect: Rect) -> None:
        l, t, _, _ = self.d.textbbox((0, 0), text, font=font)
        self.d.text((rect[0] - l, rect[1] - t), text, font=font, fill=INK)

    def place_tag(self, n: Node) -> None:
        sx0, sy0, sx1, sy1 = self.lay.symbols[n.id]
        cx, cy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
        lines = [(n.id, TAG_FONT)] + ([(n.label, SMALL_FONT)] if n.label else [])
        rects0 = [self._text_rect(t, f, 0, 0) for t, f in lines]
        w = max(r[2] - r[0] for r in rects0)
        h = sum(r[3] - r[1] for r in rects0) + 3 * (len(lines) - 1)
        cands = [
            (cx, sy0 - 6 - h / 2), (cx, sy1 + 6 + h / 2),
            (sx1 + 6 + w / 2, cy), (sx0 - 6 - w / 2, cy),
            (sx1 + 6 + w / 2, sy0 - 4 - h / 2), (sx0 - 6 - w / 2, sy0 - 4 - h / 2),
            (sx1 + 6 + w / 2, sy1 + 4 + h / 2), (sx0 - 6 - w / 2, sy1 + 4 + h / 2),
        ]
        if n.orient == "v" or n.row > 0:
            cands = cands[2:4] + cands[:2] + cands[4:]
        for cx2, cy2 in cands:
            box = (cx2 - w / 2, cy2 - h / 2, cx2 + w / 2, cy2 + h / 2)
            if self._free(box):
                break
        else:
            raise LabelError(f"no free position for tag {n.id}")
        self.lay.labels[n.id] = box
        y = box[1]
        for (text, font), r0 in zip(lines, rects0):
            lh = r0[3] - r0[1]
            tw = r0[2] - r0[0]
            self._draw_text(text, font, (cx2 - tw / 2, y, 0, 0))
            y += lh + 3

    def place_line_labels(self) -> None:
        by_line: dict[str, list[tuple[float, float, float, float]]] = {}
        for line, seg in self.lay.pipes:
            if line:
                by_line.setdefault(line, []).append(seg)
        for line, segs in by_line.items():
            r0 = self._text_rect(line, SMALL_FONT, 0, 0)
            w, h = r0[2] - r0[0], r0[3] - r0[1]
            placed = False
            for x1, y1, x2, y2 in sorted(segs, key=lambda s: -abs(s[2] - s[0]) - abs(s[3] - s[1])):
                mx, my = (x1 + x2) / 2, (y1 + y2) / 2
                if y1 == y2:
                    cands = [(mx, my + 5 + h / 2), (mx, my - 5 - h / 2)]
                else:
                    cands = [(mx + 6 + w / 2, my), (mx - 6 - w / 2, my)]
                for cx, cy in cands:
                    box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
                    if self._free(box):
                        self.lay.extra_labels.append(box)
                        self._draw_text(line, SMALL_FONT, box)
                        placed = True
                        break
                if placed:
                    break
            (self.lay.line_labels_drawn if placed else self.lay.line_labels_dropped).append(line)

    # --- frame ------------------------------------------------------------
    def frame(self) -> None:
        W, H = self.lay.width, self.lay.height
        self.d.rectangle((6, 6, W - 7, H - 7), outline=INK, width=2)
        title = f"SAFETRACE SYNTHETIC P&ID   DWG {self.p.id.upper()}"
        self._draw_text(title, TITLE_FONT, (20, 20, 0, 0))
        self.lay.reserved.append((16, 14, 20 + self.d.textlength(title, font=TITLE_FONT) + 6, 46))

        top = H - LEGEND_H
        self.d.line((6, top, W - 7, top), fill=INK, width=2)
        self._draw_text("LEGEND", TAG_FONT, (20, top + 10, 0, 0))
        samples = [
            ("gate", "open", "GATE VALVE (OPEN)"), ("gate", "closed", "GATE VALVE (CLOSED)"),
            ("globe", "open", "GLOBE VALVE"), ("ball", "open", "BALL VALVE"),
            ("check", "open", "CHECK VALVE"), ("control", "open", "CONTROL VALVE"),
        ]
        for i, (kind, state, text) in enumerate(samples):
            gx, gy = 40 + (i % 3) * 230, top + 62 + (i // 3) * 56
            fake = Node("_", "valve", kind, 0, 0, state=state)
            self._legend_valve(fake, gx, gy)
            self.d.text((gx + 26, gy - 7), text, font=SMALL_FONT, fill=INK)
        self.d.ellipse((40 + 3 * 230 - 3, top + 62 - 3, 40 + 3 * 230 + 3, top + 62 + 3), fill=INK)
        self.d.text((40 + 3 * 230 + 26, top + 55), "TEE / JUNCTION", font=SMALL_FONT, fill=INK)
        self.d.text((40 + 3 * 230 + 26, top + 111), "DRAIN / VENT", font=SMALL_FONT, fill=INK)
        self.d.polygon([(40 + 3 * 230 - 10, top + 110), (40 + 3 * 230 + 10, top + 110), (40 + 3 * 230, top + 124)],
                       outline=INK, width=2)
        self.d.text((20, H - 30), "FILLED VALVE = CLOSED, HOLLOW VALVE = OPEN. "
                    "CHECK AND CONTROL VALVES ARE NOT ISOLATION POINTS.", font=SMALL_FONT, fill=INK)
        self.lay.reserved.append((6, top - 4, W - 7, H - 7))

    def _legend_valve(self, n: Node, gx: float, gy: float) -> None:
        saved = self.xy
        self.xy = lambda c, r: (gx, gy)  # type: ignore[method-assign]
        self.valve(n)
        self.xy = saved  # type: ignore[method-assign]

    # --- main -------------------------------------------------------------
    def render(self) -> tuple[Image.Image, Layout]:
        self.frame()
        for e in self.p.edges:
            pts = [self.xy(c, r) for c, r in e.route]
            self.d.line(pts, fill=INK, width=2, joint="curve")
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                self.lay.pipes.append((e.line, (x1, y1, x2, y2)))
        for n in self.p.nodes.values():
            x, y = self.xy(n.col, n.row)
            if n.category == "valve":
                box = self.valve(n)
            elif n.category == "junction":
                self.d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=INK)
                box = (x - 4, y - 4, x + 4, y + 4)
            elif n.category == "terminal":
                box = self.terminal(n)
            else:
                box = self.equipment(n)
            self.lay.symbols[n.id] = box
        order = sorted(self.p.nodes.values(), key=lambda n: (n.category not in ("source", "target"), n.id))
        for n in order:
            if n.category in ("junction",):
                continue
            if n.category == "terminal":
                self._terminal_text(n)
                continue
            self.place_tag(n)
        self.place_line_labels()
        return self.img, self.lay

    def _terminal_text(self, n: Node) -> None:
        sx0, sy0, sx1, sy1 = self.lay.symbols[n.id]
        r0 = self._text_rect(n.label, SMALL_FONT, 0, 0)
        w, h = r0[2] - r0[0], r0[3] - r0[1]
        cx = (sx0 + sx1) / 2
        cy = sy1 + 4 + h / 2 if n.kind == "drain" else sy0 - 4 - h / 2
        for x in (cx, sx1 + 6 + w / 2, sx0 - 6 - w / 2):
            box = (x - w / 2, cy - h / 2, x + w / 2, cy + h / 2)
            if self._free(box):
                self.lay.extra_labels.append(box)
                self._draw_text(n.label, SMALL_FONT, box)
                return
        raise LabelError(f"no free position for {n.id} text")


class LabelError(RuntimeError):
    pass


def render(plant: Plant) -> tuple[Image.Image, Layout]:
    return Renderer(plant).render()


def scan(img: Image.Image, seed: int, strength: float = 1.0) -> tuple[Image.Image, float]:
    """Make a clean rendering look like a scanned paper drawing (deterministic per seed).

    Returns the image and the rotation in degrees (counter-clockwise, about the centre),
    so overlays drawn on clean coordinates can be rotated to match.
    """
    rng = np.random.default_rng(seed)
    g = img.convert("L")
    angle = float(rng.uniform(-1.2, 1.2)) * strength
    g = g.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=255)
    g = g.filter(ImageFilter.GaussianBlur(radius=0.6 * strength))
    arr = np.asarray(g).astype(np.float32)
    arr = arr * float(rng.uniform(0.85, 0.95)) + 18  # grey paper, weaker ink
    arr += rng.normal(0, 14 * strength, arr.shape)
    yy = np.linspace(0, 1, arr.shape[0])[:, None]
    arr += 20 * strength * yy * float(rng.uniform(-1, 1))  # uneven lighting
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), angle
