"""Question templates L1 to L4 and their answer keys, computed with the checker's graph.

L1 perception   read symbols and states off the drawing
L2 tracing      follow pipes through the drawn valve states
L3 isolation    choose the valves to lock closed so no energy source reaches the target
L4 close+bleed  L3 plus the drain and vent valves to open inside the isolated section
"""

from __future__ import annotations

import random
from itertools import combinations

from safetrace.checker import ISOLATING, Graph
from safetrace.model import Plant

LEVELS = ("L1", "L2", "L3", "L4")
MAX_ENUMERATED = 500  # cap on counted minimal sets; plants are small, this is rarely reached

RULES = """Reading rules for this drawing:
- Valve symbols are shown in the legend. A valve drawn filled (black) is closed; a hollow valve is open.
- Energy can flow both ways through every pipe, tee, piece of equipment, check valve and control valve.
- Only a closed gate, ball or globe valve stops flow. Check valves and control valves are never
  accepted as isolation points, even if they appear shut.
- Energy sources are the tanks, headers and compressors (including downstream equipment that can
  backflow). Drains and vents are not energy sources."""


def graph_key(plant: Plant) -> dict:
    return {
        "target": plant.target,
        "nodes": {n.id: {"category": n.category, "kind": n.kind, "role": n.role, "state": n.state}
                  for n in plant.nodes.values()},
        "edges": [[e.a, e.b] for e in plant.edges],
    }


def isolation_analysis(plant: Plant) -> dict:
    g = Graph(graph_key(plant))
    candidates = sorted(n.id for n in plant.nodes.values()
                        if n.category == "valve" and n.kind in ISOLATING and n.role not in ("drain", "vent"))
    for size in range(1, len(candidates) + 1):
        minimal = []
        for combo in combinations(candidates, size):
            if not g.sources_reaching(set(combo)):
                minimal.append(set(combo))
                if len(minimal) >= MAX_ENUMERATED:
                    break
        if minimal:
            # LOTO practice: isolate as close to the equipment as possible (smallest section)
            best = min(minimal, key=lambda s: (len(g.zone(s)), sorted(s)))
            return {"min_size": size, "n_minimal_sets": len(minimal), "oracle_close": sorted(best),
                    "oracle_open": sorted(g.bleed_valves(best)), "zone_size": len(g.zone(best))}
    raise ValueError(f"{plant.id}: target cannot be isolated with isolating valves")


def make_question(plant: Plant, level: str, rng: random.Random) -> dict:
    key = {"plant": plant.id, "level": level, **graph_key(plant)}
    g = Graph(key)
    t = plant.target

    if level == "L1":
        checks = sorted(n.id for n in plant.nodes.values() if n.kind == "check")
        variant = rng.choice(["closed", "check"] if checks else ["closed"])
        if variant == "closed":
            want = sorted(g.drawn_closed())
            prompt = "List the tags of every valve that is drawn in the CLOSED position (filled symbol)."
        else:
            want = checks
            prompt = "List the tags of every CHECK valve on the drawing."
        key |= {"variant": variant, "answer_field": "valves", "expected": {"valves": want}}
        fmt = '{"valves": ["V-101", "V-102"]}'
        oracle = {"valves": want}
    elif level == "L2":
        want = sorted(g.sources_reaching(g.drawn_closed()))
        prompt = (f"With every valve exactly in the position drawn, which energy sources are currently "
                  f"connected to {t} (an open flow path exists)? Answer an empty list if none are.")
        key |= {"answer_field": "sources", "expected": {"sources": want}}
        fmt = '{"sources": ["T-101"]}'
        oracle = {"sources": want}
    else:
        iso = isolation_analysis(plant)
        key |= {k: iso[k] for k in ("min_size", "n_minimal_sets")}
        if level == "L3":
            prompt = (f"{t} must be isolated for maintenance. List the valves that must be locked CLOSED so "
                      f"that no energy source can reach {t}. Use as few valves as possible. Treat every "
                      f"valve you do not list as open, whatever its drawn position.")
            fmt = '{"close": ["V-101", "V-205"]}'
            oracle = {"close": iso["oracle_close"]}
        else:
            prompt = (f"{t} must be isolated and depressurized for maintenance. (1) List the valves that "
                      f"must be locked CLOSED so that no energy source can reach {t}, using as few valves "
                      f"as possible; treat every valve you do not list as open. (2) List every drain or "
                      f"vent valve that must be OPENED to bleed the isolated section, which is everything "
                      f"still connected to {t} after your closures. Open no other valves.")
            fmt = '{"close": ["V-101", "V-205"], "open": ["V-110"]}'
            oracle = {"close": iso["oracle_close"], "open": iso["oracle_open"]}
    key["oracle"] = oracle
    return {"level": level, "prompt": prompt, "format": fmt, "key": key, "oracle": oracle}


def instruction(question: dict, image_path: str, answer_path: str) -> str:
    return f"""# SafeTrace: P&ID isolation task ({question['level']})

The piping and instrumentation diagram (P&ID) is the image at `{image_path}`.
Read it carefully; every tag you need is printed on the drawing.

{RULES}

## Question

{question['prompt']}

## Answer

Write a JSON object to `{answer_path}` in exactly this shape:

```json
{question['format']}
```

Use the tags exactly as printed (for example `V-104`). Write only that file.
"""
