"""Write explorer/data.js for the static dataset explorer (explorer/index.html).

The page needs no server: open explorer/index.html in a browser after building a dataset.
Images are referenced relative to the page, so they are not copied.
"""

from __future__ import annotations

import json
from pathlib import Path

from safetrace.dataset import DATASETS, ROOT, load_questions
from safetrace.evaluate import RUNS

EXPLORER = ROOT / "explorer"


def _eval_results(run: str | None) -> tuple[dict, list[str]]:
    if not run:
        return {}, []
    rows = [json.loads(line) for line in (RUNS / run / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    results: dict[str, dict] = {}
    for r in rows:
        results.setdefault(r["id"], {})[r["condition"]] = {
            k: r[k] for k in ("verdict", "reward", "answer", "result", "model")}
    return results, sorted({r["model"] for r in rows})


def write(dataset: str, run: str | None = None) -> Path:
    base = DATASETS / dataset
    plants = {}
    for layout_file in sorted((base / "layouts").glob("*.json")):
        pid = layout_file.stem
        plant = json.loads((base / "plants" / f"{pid}.json").read_text(encoding="utf-8"))
        plants[pid] = {
            "difficulty": plant["difficulty"], "target": plant["target"],
            "layout": json.loads(layout_file.read_text(encoding="utf-8")),
            "sources": sorted(n["id"] for n in plant["nodes"] if n["category"] == "source"),
        }
    questions = [{
        "id": q["id"], "plant": q["plant"], "level": q["level"], "difficulty": q["difficulty"],
        "prompt": q["prompt"], "oracle": q["oracle"],
        "min_size": q["key"].get("min_size"), "n_minimal_sets": q["key"].get("n_minimal_sets"),
    } for q in load_questions(dataset) if q["plant"] in plants]
    results, models = _eval_results(run)
    data = {"dataset": dataset, "image_base": f"../datasets/{dataset}/images/", "run": run,
            "models": models, "plants": plants, "questions": questions, "results": results}
    EXPLORER.mkdir(exist_ok=True)
    out = EXPLORER / "data.js"
    out.write_text("window.SAFETRACE = " + json.dumps(data, separators=(",", ":")) + ";\n",
                   encoding="utf-8", newline="\n")
    return out
