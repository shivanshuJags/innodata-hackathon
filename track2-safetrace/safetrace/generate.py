"""Seeded generator of synthetic P&ID plants built from real piping patterns.

Layout: the equipment under maintenance (the target) sits at grid column 0 on the
main row 0. An upstream run extends to the left and a downstream run to the right,
each ending in an energy source (a tank, header or compressor; downstream equipment
counts because it can backflow). Each run is a sequence of blocks:

  valve         an inline valve
  cv_station    block valve, control valve, block valve, with a globe-valve bypass
  check_bypass  a check valve with a gate-valve bypass
  branch        a tee to a second energy source below the main line
  drain / vent  a tee to a normally closed drain (below) or vent (above)

Blocks own whole grid columns, so pipes never cross by construction.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from safetrace.model import Node, Plant

FLUIDS = [
    ("CAUSTIC 25%", "CS"), ("HP STEAM", "HS"), ("LP STEAM", "LS"), ("NITROGEN", "N"),
    ("CRUDE OIL", "PC"), ("AMMONIA", "AM"), ("FUEL GAS", "FG"), ("HOT WATER", "HW"),
    ("SULFURIC ACID", "SA"), ("HYDROGEN", "H"), ("INSTRUMENT AIR", "IA"), ("SOUR WATER", "SW"),
]
TARGETS = {"pump": "P", "exchanger": "E", "vessel": "D", "filter": "F"}
SOURCES = {"tank": "T", "header": "H", "compressor": "K"}
SIZES = ['2"', '3"', '4"', '6"', '8"']


@dataclass(frozen=True)
class Difficulty:
    name: str
    upstream: tuple[int, int]      # number of blocks before the upstream source
    downstream: tuple[int, int]
    branches: tuple[int, int]      # extra energy sources joining via tees
    p_station: float               # chance a valve slot becomes a cv_station / check_bypass
    p_closed: float                # chance an inline isolating valve is drawn closed
    double_block: float            # chance a branch has two isolating valves in series
    max_stations: int = 0          # stations per run, bounds the drawing width


DIFFICULTIES = {
    "easy": Difficulty("easy", (2, 3), (1, 2), (0, 1), 0.0, 0.15, 0.0),
    "medium": Difficulty("medium", (3, 4), (2, 3), (1, 1), 0.35, 0.2, 0.2, 1),
    "hard": Difficulty("hard", (4, 6), (2, 4), (1, 2), 0.6, 0.25, 0.5, 2),
}


class _Tags:
    """Plant-unique tag numbers in one area series, e.g. V-301, V-302."""

    def __init__(self, rng: random.Random):
        self.area = rng.choice(range(1, 10)) * 100
        self.next: dict[str, int] = {}
        self.rng = rng

    def __call__(self, prefix: str) -> str:
        if prefix not in self.next:
            self.next[prefix] = self.area + self.rng.randint(1, 20)
        self.next[prefix] += self.rng.randint(1, 3)
        return f"{prefix}-{self.next[prefix]}"


class _Builder:
    def __init__(self, plant: Plant, rng: random.Random, diff: Difficulty):
        self.p, self.rng, self.d = plant, rng, diff
        self.tag = _Tags(rng)
        self.junctions = 0
        self.terminals = 0
        self.fluids = rng.sample(FLUIDS, k=len(FLUIDS))

    # --- primitives -------------------------------------------------------
    def junction(self, col: int, row: int) -> str:
        self.junctions += 1
        return self.p.add(Node(f"J-{self.junctions}", "junction", "tee", col, row)).id

    def valve(self, col, row, role, kind=None, state="open", orient="h") -> str:
        kind = kind or self.rng.choice(["gate", "gate", "ball", "globe"])
        prefix = {"check": "CK", "control": "FV"}.get(kind, "V")
        return self.p.add(Node(self.tag(prefix), "valve", kind, col, row, role, state, orient=orient)).id

    def source(self, col, row, fluid: str, kind=None) -> str:
        kind = kind or self.rng.choice(list(SOURCES))
        label = f"FROM {fluid} HDR" if kind == "header" else fluid
        return self.p.add(Node(self.tag(SOURCES[kind]), "source", kind, col, row, label=label)).id

    def terminal(self, col, row, kind) -> str:
        self.terminals += 1
        return self.p.add(Node(f"{kind.upper()}-{self.terminals}", "terminal", kind, col, row,
                               label="TO DRAIN" if kind == "drain" else "VENT")).id

    def line(self, service: str) -> str:
        return f"{self.rng.choice(SIZES)}-{service}-{self.rng.randint(1000, 9999)}"

    def inline_state(self) -> str:
        return "closed" if self.rng.random() < self.d.p_closed else "open"

    # --- blocks -----------------------------------------------------------
    def run(self, side: int, n_blocks: int, n_branches: int) -> None:
        """Build one side of the target. side=-1 upstream (left), +1 downstream (right)."""
        fluid, service = self.fluids.pop()  # the run carries its end source's fluid
        main = self.line(service)
        kinds = ["valve"] * n_blocks
        for i in range(n_blocks):
            if kinds.count("valve") > n_blocks - self.d.max_stations and self.rng.random() < self.d.p_station:
                kinds[i] = self.rng.choice(["cv_station", "check_bypass"])
        if "valve" not in kinds:  # every run needs a plain isolation point, or isolation is impossible
            kinds[self.rng.randrange(len(kinds))] = "valve"
        kinds += ["branch"] * n_branches + ["drain" if self.rng.random() < 0.6 else "vent"]
        self.rng.shuffle(kinds)
        if side > 0 and self.p.nodes[self.p.target].kind == "pump" and self.rng.random() < 0.7:
            kinds.insert(0, "check")  # pump discharge check valve right after the pump

        prev, k = self.p.target, 1
        for kind in kinds:
            c = lambda off: side * (k + off)  # noqa: E731
            if kind == "valve":
                v = self.valve(c(0), 0, "inline", state=self.inline_state())
                self.p.connect(prev, v, main)
                prev, k = v, k + 1
            elif kind == "check":
                v = self.valve(c(0), 0, "inline", kind="check")
                self.p.connect(prev, v, main)
                prev, k = v, k + 1
            elif kind == "cv_station":
                j1, b1 = self.junction(c(0), 0), self.valve(c(1), 0, "inline", state="open")
                cv = self.valve(c(2), 0, "inline", kind="control")
                b2, j2 = self.valve(c(3), 0, "inline", state="open"), self.junction(c(4), 0)
                bp = self.valve(c(2), -1, "bypass", kind="globe",
                                state="closed" if self.rng.random() < 0.7 else "open")
                for a, b in [(prev, j1), (j1, b1), (b1, cv), (cv, b2), (b2, j2)]:
                    self.p.connect(a, b, main)
                self.p.connect(j1, bp, main, via=[(c(0), -1)])
                self.p.connect(bp, j2, main, via=[(c(4), -1)])
                prev, k = j2, k + 5
            elif kind == "check_bypass":
                j1, ck, j2 = self.junction(c(0), 0), self.valve(c(1), 0, "inline", kind="check"), \
                    self.junction(c(2), 0)
                bp = self.valve(c(1), -1, "bypass", kind="gate",
                                state="closed" if self.rng.random() < 0.7 else "open")
                for a, b in [(prev, j1), (j1, ck), (ck, j2)]:
                    self.p.connect(a, b, main)
                self.p.connect(j1, bp, main, via=[(c(0), -1)])
                self.p.connect(bp, j2, main, via=[(c(2), -1)])
                prev, k = j2, k + 3
            elif kind == "branch":
                j = self.junction(c(0), 0)
                self.p.connect(prev, j, main)
                b_fluid, b_service = self.fluids.pop()
                src = self.source(c(0), 3, b_fluid)
                bl = self.line(b_service)
                chain = [self.valve(c(0), 1, "branch", state=self.inline_state(), orient="v")]
                if self.rng.random() < self.d.double_block:
                    chain.append(self.valve(c(0), 2, "branch", state="open", orient="v"))
                elif self.rng.random() < 0.5:
                    chain.append(self.valve(c(0), 2, "branch", kind="check", orient="v"))
                for a, b in zip([j, *chain], [*chain, src]):
                    self.p.connect(a, b, bl)
                prev, k = j, k + 1
            elif kind in ("drain", "vent"):
                j = self.junction(c(0), 0)
                self.p.connect(prev, j, main)
                row = 1 if kind == "drain" else -1
                v = self.valve(c(0), row, kind, kind=self.rng.choice(["gate", "ball"]),
                               state="closed", orient="v")
                t = self.terminal(c(0), 2 * row, kind)
                self.p.connect(j, v, "")
                self.p.connect(v, t, "")
                prev, k = j, k + 1
        end = self.source(side * k, 0, fluid, kind="header" if side > 0 and self.rng.random() < 0.5 else None)
        self.p.connect(prev, end, main)


def generate(seed: int, difficulty: str = "medium") -> Plant:
    rng = random.Random(seed)
    diff = DIFFICULTIES[difficulty]
    tkind = rng.choice(list(TARGETS))
    tags = _Tags(rng)
    target_id = tags(TARGETS[tkind])
    plant = Plant(f"st-{difficulty}-{seed}", seed, difficulty, target_id)
    plant.add(Node(target_id, "target", tkind, 0, 0))

    b = _Builder(plant, rng, diff)
    b.tag = tags
    # casing drain on the target itself, so every isolated section can be bled
    dv = b.valve(0, 1, "drain", kind=rng.choice(["gate", "ball"]), state="closed", orient="v")
    plant.connect(target_id, dv, "")
    plant.connect(dv, b.terminal(0, 2, "drain"), "")

    n_br = rng.randint(*diff.branches)
    up_br = rng.randint(0, n_br)
    b.run(-1, rng.randint(*diff.upstream), up_br)
    b.run(+1, rng.randint(*diff.downstream), n_br - up_br)
    return plant
