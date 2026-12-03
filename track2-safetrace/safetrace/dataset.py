"""Build a validated dataset: plants, clean and scanned images, questions and answer keys.

Layout of datasets/<name>/:
  plants/<plant>.json        the plant graph (source of truth, regenerable from seed)
  images/<plant>.png         clean rendering        (regenerable, not committed)
  images/<plant>-scan.png    scanned-paper rendering
  netlists/<plant>.txt       text form of the same plant (text-only control condition)
  layouts/<plant>.json       drawn symbol boxes and scan rotation, for the explorer overlays
  questions.jsonl            one line per (plant, level): prompt, format, key, oracle
  report.json                validation results and dataset statistics
"""

from __future__ import annotations

import json
import random
import time
from collections import Counter
from pathlib import Path

from safetrace.generate import generate
from safetrace.questions import LEVELS, isolation_analysis, make_question
from safetrace.render import LabelError, render, scan
from safetrace.validate import validate_drawing, validate_plant, validate_question

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "datasets"


def build_plant(seed: int, difficulty: str) -> tuple[object, object, object, list[str]]:
    plant = generate(seed, difficulty)
    problems = validate_plant(plant)
    try:
        img, lay = render(plant)
        problems += validate_drawing(plant, lay)
    except LabelError as e:
        img, lay = None, None
        problems.append(str(e))
    try:
        isolation_analysis(plant)
    except ValueError as e:
        problems.append(str(e))
    return plant, img, lay, problems


def build(name: str, per_difficulty: int, start_seed: int = 0) -> dict:
    out = DATASETS / name
    for sub in ("plants", "images", "netlists", "layouts"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    started = time.time()
    questions, rejected, stats = [], [], Counter()
    for difficulty in ("easy", "medium", "hard"):
        seed, kept = start_seed, 0
        while kept < per_difficulty:
            plant, img, lay, problems = build_plant(seed, difficulty)
            qs = [make_question(plant, lvl, random.Random(seed * 10 + i)) for i, lvl in enumerate(LEVELS)] \
                if not problems else []
            for q in qs:
                problems += validate_question(q, seed)
            if problems:
                rejected.append({"plant": plant.id, "problems": problems[:5]})
                seed += 1
                continue
            (out / "plants" / f"{plant.id}.json").write_text(plant.to_json(), encoding="utf-8")
            (out / "netlists" / f"{plant.id}.txt").write_text(plant.netlist(), encoding="utf-8")
            img.save(out / "images" / f"{plant.id}.png", optimize=True)
            scanned, angle = scan(img, seed)
            scanned.save(out / "images" / f"{plant.id}-scan.png", optimize=True)
            (out / "layouts" / f"{plant.id}.json").write_text(json.dumps({
                "width": lay.width, "height": lay.height, "scan_angle": round(angle, 4),
                "symbols": {nid: [round(v, 1) for v in box] for nid, box in lay.symbols.items()
                            if plant.nodes[nid].category != "junction"},
            }), encoding="utf-8")
            for q in qs:
                questions.append({"id": f"{plant.id}-{q['level']}", "plant": plant.id,
                                  "difficulty": difficulty, **q})
                if q["level"] == "L3":
                    stats[f"{difficulty}.min_size={q['key']['min_size']}"] += 1
                    stats[f"{difficulty}.multiple_minimal_sets"] += q["key"]["n_minimal_sets"] > 1
            stats[f"{difficulty}.nodes"] += len(plant.nodes)
            stats[f"{difficulty}.line_labels_dropped"] += len(lay.line_labels_dropped)
            kept += 1
            seed += 1
    with (out / "questions.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for q in questions:
            f.write(json.dumps(q) + "\n")
    report = {
        "dataset": name, "plants": per_difficulty * 3, "questions": len(questions),
        "rejected_plants": len(rejected), "rejections": rejected[:50],
        "stats": dict(sorted(stats.items())), "seconds": round(time.time() - started, 1),
        "checks": ["plant graph", "drawing geometry and labels",
                   "oracle scores 1.0", "adversarial answers score as specified"],
    }
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def load_questions(name: str) -> list[dict]:
    with (DATASETS / name / "questions.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]
