"""Variation check: tasks must differ in behaviour, not just wording.

Signals per pair of tasks:
- category (must differ)
- instruction similarity: Jaccard of word 3-grams (must stay below 0.25)
- added-code similarity: Jaccard of identifiers in added patch lines (below 0.5)
"""

from __future__ import annotations

import itertools
import re

from taskfactory.spec import TaskSpec

MIN_TASKS = 5
MAX_INSTRUCTION_SIMILARITY = 0.25
MAX_CODE_SIMILARITY = 0.5


def _shingles(text: str, k: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    return {tuple(words[i:i + k]) for i in range(len(words) - k + 1)}


def _identifiers(patch: str) -> set[str]:
    added = "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++"))
    return set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", added))


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def check(specs: list[TaskSpec]) -> dict:
    problems, pairs = [], []
    if len(specs) < MIN_TASKS:
        problems.append(f"only {len(specs)} tasks (need {MIN_TASKS})")
    for a, b in itertools.combinations(specs, 2):
        inst = _jaccard(_shingles(a.instruction), _shingles(b.instruction))
        code = _jaccard(_identifiers(a.patch), _identifiers(b.patch))
        pairs.append({"a": a.id, "b": b.id, "instruction_similarity": round(inst, 3),
                      "code_similarity": round(code, 3), "same_category": a.category == b.category})
        if a.category == b.category:
            problems.append(f"{a.id} and {b.id} share category {a.category}")
        if inst > MAX_INSTRUCTION_SIMILARITY:
            problems.append(f"{a.id} and {b.id} instructions too similar ({inst:.2f})")
        if code > MAX_CODE_SIMILARITY:
            problems.append(f"{a.id} and {b.id} implementations too similar ({code:.2f})")
    return {
        "passed": not problems,
        "tasks": len(specs),
        "categories": sorted({s.category for s in specs}),
        "touched_source_files": sorted({f for s in specs for f in s.touched_source_files}),
        "problems": problems,
        "pairs": pairs,
    }
