"""Plant model: a P&ID as a graph of equipment, valves and pipes.

Positions are grid cells (col, row). The renderer owns pixel geometry; the solver
and checker only use ids, kinds, roles and edges.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

# Valve kinds. Only these count as positive isolation under lockout/tagout (LOTO) rules:
# check valves leak by design and control valves can be driven open by their controller.
ISOLATING_VALVES = ("gate", "ball", "globe")
NON_ISOLATING_VALVES = ("check", "control")
VALVE_KINDS = ISOLATING_VALVES + NON_ISOLATING_VALVES

SOURCE_KINDS = ("tank", "header", "compressor")
TARGET_KINDS = ("pump", "exchanger", "vessel", "filter")
TERMINAL_KINDS = ("drain", "vent")


@dataclass
class Node:
    id: str            # the tag printed on the drawing, e.g. V-104
    category: str      # source | target | valve | junction | terminal
    kind: str          # see the *_KINDS tuples; "tee" for junctions
    col: int
    row: int
    role: str = ""     # valves: inline | bypass | branch | drain | vent
    state: str = "open"  # valves: open | closed (as drawn)
    label: str = ""    # extra text under the tag (fluid, service)
    orient: str = "h"  # h | v: pipe direction through the symbol

    @property
    def isolating(self) -> bool:
        return self.category == "valve" and self.kind in ISOLATING_VALVES


@dataclass
class Edge:
    a: str
    b: str
    line: str                       # line number printed on the drawing, may be ""
    route: list[tuple[int, int]]    # grid points from a to b, including both ends


@dataclass
class Plant:
    id: str
    seed: int
    difficulty: str
    target: str
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)

    def add(self, node: Node) -> Node:
        if node.id in self.nodes:
            raise ValueError(f"duplicate tag {node.id}")
        self.nodes[node.id] = node
        return node

    def connect(self, a: str, b: str, line: str = "", via: list[tuple[int, int]] | None = None) -> None:
        na, nb = self.nodes[a], self.nodes[b]
        route = [(na.col, na.row), *(via or []), (nb.col, nb.row)]
        self.edges.append(Edge(a, b, line, route))

    def neighbours(self) -> dict[str, list[str]]:
        adj: dict[str, list[str]] = {n: [] for n in self.nodes}
        for e in self.edges:
            adj[e.a].append(e.b)
            adj[e.b].append(e.a)
        return adj

    def of(self, category: str) -> list[Node]:
        return [n for n in self.nodes.values() if n.category == category]

    def to_dict(self) -> dict:
        return {
            "id": self.id, "seed": self.seed, "difficulty": self.difficulty, "target": self.target,
            "nodes": [asdict(n) for n in self.nodes.values()],
            "edges": [{**asdict(e), "route": [list(p) for p in e.route]} for e in self.edges],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Plant":
        p = cls(d["id"], d["seed"], d["difficulty"], d["target"])
        for n in d["nodes"]:
            p.add(Node(**n))
        for e in d["edges"]:
            p.edges.append(Edge(e["a"], e["b"], e["line"], [tuple(x) for x in e["route"]]))
        return p

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=1)

    def netlist(self) -> str:
        """Text rendering of the same plant, for the text-only control condition."""
        lines = [f"PLANT {self.id}  (target equipment: {self.target})", "", "EQUIPMENT AND VALVES:"]
        for n in sorted(self.nodes.values(), key=lambda n: n.id):
            if n.category == "junction":
                continue
            desc = f"{n.category} {n.kind}"
            if n.category == "valve" and n.kind in ISOLATING_VALVES:
                desc += f", drawn {n.state}"
            if n.label:
                desc += f", {n.label}"
            lines.append(f"  {n.id}: {desc}")
        lines += ["", "PIPE CONNECTIONS (tees are shown as J-n):"]
        for e in self.edges:
            lines.append(f"  {e.a} -- {e.b}" + (f"   [line {e.line}]" if e.line else ""))
        return "\n".join(lines)
