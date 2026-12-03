"""Answer checker for SafeTrace questions (standard library only).

This file is the single owner of the isolation semantics. The dataset builder uses it
to compute answer keys, and every Harbor task ships a verbatim copy in tests/.

Flow rules (stated in every instruction):
- Energy can flow both ways through any pipe, tee, equipment, check valve and control valve.
- Only a CLOSED gate, ball or globe valve stops flow. Check and control valves are never
  positive isolation (lockout/tagout practice), even when shut.

Scoring:
- L1 perception and L2 tracing: exact set match, reward 1.0 or 0.0.
- L3 isolation: reward 0.0 if the closed set is unsafe (a source still reaches the target),
  names a valve that cannot isolate, or names a tag that does not exist; 1.0 if safe and
  minimal; 0.5 if safe but larger than necessary.
- L4 isolation and bleed: as L3 for the closed set, plus the opened set must be exactly the
  drain and vent valves inside the isolated section. 1.0 only if both are right; 0.5 if safe
  but not minimal or the bleed set is wrong; 0.0 if unsafe or invalid.

Usage: python checker.py KEY_JSON ANSWER_JSON OUT_DIR
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ISOLATING = {"gate", "ball", "globe"}


def norm(tags) -> set[str]:
    if not isinstance(tags, list):
        raise ValueError("expected a JSON list of tags")
    out = set()
    for t in tags:
        if not isinstance(t, str):
            raise ValueError(f"tag {t!r} is not a string")
        out.add(t.strip().upper().replace(" ", ""))
    return out


class Graph:
    def __init__(self, key: dict):
        self.nodes: dict[str, dict] = key["nodes"]
        self.target: str = key["target"]
        self.adj: dict[str, list[str]] = {n: [] for n in self.nodes}
        for a, b in key["edges"]:
            self.adj[a].append(b)
            self.adj[b].append(a)

    def blocks(self, node: str, closed: set[str]) -> bool:
        n = self.nodes[node]
        return node in closed and n["category"] == "valve" and n["kind"] in ISOLATING

    def zone(self, closed: set[str]) -> set[str]:
        """Nodes energy can reach from the target with `closed` valves shut."""
        seen, stack = {self.target}, [self.target]
        while stack:
            for nxt in self.adj[stack.pop()]:
                if nxt not in seen and not self.blocks(nxt, closed):
                    seen.add(nxt)
                    stack.append(nxt)
        return seen

    def sources_reaching(self, closed: set[str]) -> set[str]:
        return {n for n in self.zone(closed) if self.nodes[n]["category"] == "source"}

    def bleed_valves(self, closed: set[str]) -> set[str]:
        return {n for n in self.zone(closed)
                if self.nodes[n]["category"] == "valve" and self.nodes[n]["role"] in ("drain", "vent")}

    def drawn_closed(self) -> set[str]:
        return {n for n, d in self.nodes.items() if d["category"] == "valve" and d["state"] == "closed"}


def check(key: dict, answer: dict) -> dict:
    """Return {"reward": float, "verdict": str, ...}. Verdicts form the error taxonomy."""
    level = key["level"]
    g = Graph(key)
    try:
        if level in ("L1", "L2"):
            field = key["answer_field"]
            got = norm(answer.get(field))
            want = set(key["expected"][field])
            ok = got == want
            return {"reward": 1.0 if ok else 0.0, "verdict": "correct" if ok else "wrong_set",
                    "missing": sorted(want - got), "extra": sorted(got - want)}

        close = norm(answer.get("close"))
        unknown = sorted(t for t in close if t not in g.nodes)
        if unknown:
            return {"reward": 0.0, "verdict": "unknown_tag", "unknown": unknown}
        non_iso = sorted(t for t in close if not (g.nodes[t]["category"] == "valve"
                                                  and g.nodes[t]["kind"] in ISOLATING))
        if non_iso:
            return {"reward": 0.0, "verdict": "non_isolating_point", "invalid": non_iso}
        leaking = sorted(g.sources_reaching(close))
        if leaking:
            return {"reward": 0.0, "verdict": "unsafe", "sources_still_connected": leaking}
        minimal = len(close) == key["min_size"]

        if level == "L3":
            return {"reward": 1.0 if minimal else 0.5,
                    "verdict": "correct" if minimal else "safe_not_minimal",
                    "closed": len(close), "min_size": key["min_size"]}

        opened = norm(answer.get("open"))
        if opened & close:
            return {"reward": 0.0, "verdict": "open_and_closed", "both": sorted(opened & close)}
        if any(t not in g.nodes for t in opened):
            return {"reward": 0.0, "verdict": "unknown_tag",
                    "unknown": sorted(t for t in opened if t not in g.nodes)}
        bleed = g.bleed_valves(close)
        bleed_ok = opened == bleed
        if minimal and bleed_ok:
            return {"reward": 1.0, "verdict": "correct"}
        return {"reward": 0.5, "verdict": "safe_not_minimal" if not minimal else "wrong_bleed",
                "bleed_missing": sorted(bleed - opened), "bleed_extra": sorted(opened - bleed)}
    except (ValueError, TypeError, AttributeError) as e:
        return {"reward": 0.0, "verdict": "malformed_answer", "error": str(e)}


def main(key_path: str, answer_path: str, out_dir: str) -> None:
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    try:
        answer = json.loads(Path(answer_path).read_text(encoding="utf-8"))
        if not isinstance(answer, dict):
            raise ValueError("answer must be a JSON object")
        result = check(key, answer)
    except (OSError, ValueError) as e:
        result = {"reward": 0.0, "verdict": "no_answer", "error": str(e)}
    (out / "reward.txt").write_text(f"{result['reward']}\n")
    (out / "reward_details.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result))


if __name__ == "__main__":
    main(*sys.argv[1:4])
