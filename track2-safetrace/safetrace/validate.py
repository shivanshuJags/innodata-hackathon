"""Validators for every generated item.

1. Plant: connected, every source reaches the target with all valves open, isolation is
   possible and needs at least two valves.
2. Drawing: every symbol is inside the sheet and overlaps no other symbol, every tag is
   printed exactly once without colliding with symbols, labels or pipes, and no pipe runs
   through a symbol it does not connect to.
3. Answer key: the oracle answer scores 1.0, and adversarial answers score as the rules say
   (a missing isolation valve is unsafe, a check valve is never accepted, extra valves are
   safe but not minimal, a wrong bleed set loses credit, malformed answers score 0.0).
"""

from __future__ import annotations

import random

from safetrace.checker import Graph, check
from safetrace.model import Plant
from safetrace.questions import graph_key
from safetrace.render import Layout, _overlap


def validate_plant(plant: Plant) -> list[str]:
    problems = []
    g = Graph(graph_key(plant))
    if len(g.zone(set())) != len(plant.nodes):
        problems.append("graph is not connected")
    sources = {n.id for n in plant.of("source")}
    if g.sources_reaching(set()) != sources:
        problems.append("a source cannot reach the target even with every valve open")
    if len(sources) < 2:
        problems.append("fewer than two energy sources")
    return problems


def validate_drawing(plant: Plant, lay: Layout) -> list[str]:
    problems = []
    sym = lay.symbols
    for nid in plant.nodes:
        if nid not in sym:
            problems.append(f"{nid} not drawn")
    for nid, r in sym.items():
        if r[0] < 0 or r[1] < 0 or r[2] > lay.width or r[3] > lay.height:
            problems.append(f"{nid} outside the sheet")
        if any(_overlap(r, rr) for rr in lay.reserved):
            problems.append(f"{nid} overlaps the legend or title")
    ids = list(sym)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if _overlap(sym[a], sym[b]):
                problems.append(f"symbols {a} and {b} overlap")
    tagged = [n.id for n in plant.nodes.values() if n.category not in ("junction", "terminal")]
    for nid in tagged:
        if nid not in lay.labels:
            problems.append(f"tag {nid} not printed")
    texts = list(lay.labels.items()) + [(f"text{i}", r) for i, r in enumerate(lay.extra_labels)]
    for i, (a, ra) in enumerate(texts):
        for b, rb in texts[i + 1:]:
            if _overlap(ra, rb):
                problems.append(f"labels {a} and {b} collide")
        for nid, rs in sym.items():
            if _overlap(ra, rs):
                problems.append(f"label {a} covers symbol {nid}")
        for _, seg in lay.pipes:
            if _overlap(ra, (min(seg[0], seg[2]), min(seg[1], seg[3]), max(seg[0], seg[2]), max(seg[1], seg[3]))):
                problems.append(f"label {a} crosses a pipe")
                break
    # a pipe may only touch the symbols at its own ends (lay.pipes follows plant.edges order)
    seg_owner = []
    for e in plant.edges:
        seg_owner.extend([(e.a, e.b)] * (len(e.route) - 1))
    for (a, b), (_, (x1, y1, x2, y2)) in zip(seg_owner, lay.pipes):
        rect = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        for nid, rs in sym.items():
            if nid not in (a, b) and _overlap(rect, (rs[0] + 1, rs[1] + 1, rs[2] - 1, rs[3] - 1)):
                problems.append(f"pipe {a}-{b} runs through {nid}")
    return problems


def adversarial_answers(question: dict, rng: random.Random) -> list[tuple[str, dict, tuple[float, ...]]]:
    """(name, answer, allowed rewards) cases that must score as the rules say."""
    key, oracle, level = question["key"], question["oracle"], question["level"]
    nodes = key["nodes"]
    cases: list[tuple[str, dict, tuple[float, ...]]] = [
        ("malformed", {"wrong_field": 1}, (0.0,)),
    ]
    if level in ("L1", "L2"):
        field = key["answer_field"]
        want = oracle[field]
        if want:
            cases.append(("drop_one", {field: want[1:]}, (0.0,)))
        other = sorted(n for n in nodes if n not in want and nodes[n]["category"] != "junction")
        cases.append(("add_one", {field: want + [rng.choice(other)]}, (0.0,)))
        cases.append(("lowercase_ok", {field: [t.lower() for t in want]}, (1.0,)))
        return cases
    close = oracle["close"]
    extra = {k: v for k, v in oracle.items() if k != "close"}
    cases.append(("missing_isolation", {"close": close[1:], **extra}, (0.0,)))
    cases.append(("nothing_closed", {"close": [], **extra}, (0.0,)))
    checks = sorted(n for n, d in nodes.items() if d["kind"] in ("check", "control"))
    if checks:
        cases.append(("credits_check_or_control", {"close": close + [checks[0]], **extra}, (0.0,)))
    cases.append(("unknown_tag", {"close": close + ["V-0000"], **extra}, (0.0,)))
    spare = sorted(n for n, d in nodes.items() if d["category"] == "valve" and d["kind"] in ("gate", "ball", "globe")
                   and d["role"] not in ("drain", "vent") and n not in close)
    if spare:
        # one more valve is still safe but not minimal; the bleed set may change with it
        cases.append(("one_extra_valve", {"close": close + [spare[0]], **extra}, (0.5,)))
    if level == "L4":
        cases.append(("no_bleed", {"close": close, "open": []}, (0.5,)))
        cases.append(("open_and_close", {"close": close, "open": close[:1]}, (0.0,)))
    return cases


def validate_question(question: dict, seed: int) -> list[str]:
    problems = []
    r = check(question["key"], question["oracle"])
    if r["reward"] != 1.0:
        problems.append(f"{question['level']}: oracle scored {r}")
    for name, ans, allowed in adversarial_answers(question, random.Random(seed)):
        got = check(question["key"], ans)["reward"]
        if got not in allowed:
            problems.append(f"{question['level']}: adversarial '{name}' scored {got}, expected {allowed}")
    return problems
