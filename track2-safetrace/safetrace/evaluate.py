"""Evaluate a Gemini model on SafeTrace and report accuracy, unsafe-answer rate and error taxonomy.

Conditions for the same question:
  image  the clean drawing
  scan   the scanned-paper drawing
  text   the netlist only (no image): the gap to `image` measures perception errors

Results are appended to eval/runs/<run>/results.jsonl, so an interrupted run resumes.

Environment: GEMINI_API_KEY and GEMINI_EVAL_MODEL (or GEMINI_MODEL). Track 1's .env is read
too, so one key serves both tracks. A run holds one model's answers only.
"""

from __future__ import annotations

import base64
import json
import os
import random
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from safetrace.checker import check
from safetrace.dataset import DATASETS, ROOT, load_questions
from safetrace.questions import RULES

API = "https://generativelanguage.googleapis.com/v1beta"
RUNS = ROOT / "eval" / "runs"
UNSAFE = {"unsafe", "non_isolating_point"}


def _load_env() -> None:
    for env in (ROOT / ".env", ROOT.parent / "track1-coding-factory" / ".env"):
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                key, sep, value = line.strip().partition("=")
                if sep and not key.startswith("#") and value.strip():
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Unavailable(RuntimeError):
    """The model cannot answer now (quota exhausted or persistently overloaded); resume later."""


class Gemini:
    """One model per evaluation run, so every score in a run belongs to the same model.

    Unlike the Track 1 authoring client there is no fallback chain: a benchmark measures one
    model. Overload is retried with backoff on the same model; an exhausted quota stops the run,
    which resumes from results.jsonl when re-run.
    """

    MAX_OVERLOADED = 12  # consecutive 5xx before giving up for now

    def __init__(self) -> None:
        _load_env()
        self.key = os.environ.get("GEMINI_API_KEY") or ""
        model = os.environ.get("GEMINI_EVAL_MODEL") or os.environ.get("GEMINI_MODEL") or ""
        if not self.key or not model:
            raise SystemExit("Set GEMINI_API_KEY and GEMINI_EVAL_MODEL (or GEMINI_MODEL)")
        self.model = model.strip().removeprefix("models/")

    def ask(self, parts: list[dict]) -> tuple[str, dict]:
        body = json.dumps({"contents": [{"role": "user", "parts": parts}],
                           "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"}}).encode()
        overloaded, delay = 0, 10.0
        while True:
            req = urllib.request.Request(f"{API}/models/{self.model}:generateContent", data=body, method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": self.key})
            try:
                with urllib.request.urlopen(req, timeout=300) as resp:
                    data = json.loads(resp.read())
                break
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")
                if e.code == 429:
                    wait = _retry_delay(detail) or delay
                    if wait > 300:
                        raise Unavailable(f"{self.model} quota exhausted (wait {wait:.0f}s)") from e
                    time.sleep(wait + random.uniform(0, 2))
                elif e.code in (500, 503):
                    overloaded += 1
                    if overloaded >= self.MAX_OVERLOADED:
                        raise Unavailable(f"{self.model} overloaded {overloaded} times in a row") from e
                    print(f"  [llm] {self.model} overloaded, retrying in {delay:.0f}s", flush=True)
                    time.sleep(delay + random.uniform(0, 2))
                    delay = min(delay * 2, 120)
                else:
                    raise RuntimeError(f"Gemini HTTP {e.code} from {self.model}: {detail[:300]}") from e
            except (urllib.error.URLError, TimeoutError):
                time.sleep(delay)
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
        return text, data.get("usageMetadata", {})


def _retry_delay(detail: str) -> float | None:
    try:
        for d in json.loads(detail)["error"].get("details", []):
            if "retryDelay" in d:
                return float(d["retryDelay"].rstrip("s"))
    except (ValueError, KeyError, TypeError):
        pass
    return None


def prompt_text(q: dict, condition: str, netlist: str) -> str:
    source = ("The P&ID is given below as a text netlist instead of an image.\n\n" + netlist
              if condition == "text" else "The attached image is the P&ID.")
    return (f"{source}\n\n{RULES}\n\nQuestion: {q['prompt']}\n\n"
            f"Reply with only a JSON object in exactly this shape: {q['format']}\n"
            f"Use the tags exactly as printed.")


def sample(questions: list[dict], per_cell: int, seed: int = 0) -> list[dict]:
    """per_cell questions for every (difficulty, level) cell, chosen reproducibly."""
    rng = random.Random(seed)
    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for q in questions:
        cells[(q["difficulty"], q["level"])].append(q)
    picked = []
    for key in sorted(cells):
        picked += rng.sample(cells[key], min(per_cell, len(cells[key])))
    return picked


def run(dataset: str, run_name: str, per_cell: int, conditions: list[str]) -> Path:
    out = RUNS / run_name
    out.mkdir(parents=True, exist_ok=True)
    results_file = out / "results.jsonl"
    gem = Gemini()
    done = set()
    if results_file.exists():
        for line in results_file.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["model"] != gem.model:
                raise SystemExit(f"run {run_name} holds {r['model']} answers; use another run name for {gem.model}")
            done.add((r["id"], r["condition"]))
    items = sample(load_questions(dataset), per_cell)
    todo = [(q, c) for q in items for c in conditions if (q["id"], c) not in done]
    print(f"{len(items)} questions x {len(conditions)} conditions; {len(todo)} calls to make", flush=True)
    with results_file.open("a", encoding="utf-8", newline="\n") as f:
        for n, (q, cond) in enumerate(todo, 1):
            netlist = (DATASETS / dataset / "netlists" / f"{q['plant']}.txt").read_text(encoding="utf-8")
            parts = [{"text": prompt_text(q, cond, netlist)}]
            if cond != "text":
                img = DATASETS / dataset / "images" / f"{q['plant']}{'-scan' if cond == 'scan' else ''}.png"
                parts.insert(0, {"inline_data": {"mime_type": "image/png",
                                                 "data": base64.b64encode(img.read_bytes()).decode()}})
            started = time.time()
            try:
                text, usage = gem.ask(parts)
            except Unavailable as e:
                print(f"stopping: {e}", flush=True)
                break
            try:
                answer = json.loads(text)
                if not isinstance(answer, dict):
                    raise ValueError("not an object")
                result = check(q["key"], answer)
            except ValueError:
                answer, result = None, {"reward": 0.0, "verdict": "unparseable"}
            row = {"id": q["id"], "condition": cond, "level": q["level"], "difficulty": q["difficulty"],
                   "model": gem.model, "reward": result["reward"], "verdict": result["verdict"],
                   "result": result, "answer": answer, "raw": text[:2000], "usage": usage,
                   "seconds": round(time.time() - started, 1)}
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"[{n}/{len(todo)}] {q['id']} {cond}: {result['verdict']} ({result['reward']})", flush=True)
    summarize(run_name)
    return out


def summarize(run_name: str) -> Path:
    out = RUNS / run_name
    rows = [json.loads(line) for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    conds = [c for c in ("image", "scan", "text") if any(r["condition"] == c for r in rows)]

    def mean(rs):
        return f"{sum(r['reward'] for r in rs) / len(rs):.2f} (n={len(rs)})" if rs else "-"

    lines = [f"# SafeTrace evaluation: {run_name}", "",
             f"Models: {', '.join(sorted({r['model'] for r in rows}))}", "",
             "## Mean reward by level", "", "| Level | " + " | ".join(conds) + " |",
             "|---|" + "---|" * len(conds)]
    for lvl in ("L1", "L2", "L3", "L4"):
        lines.append(f"| {lvl} | " + " | ".join(mean([r for r in rows if r["level"] == lvl and r["condition"] == c])
                                              for c in conds) + " |")
    lines += ["", "## Mean reward by difficulty", "", "| Difficulty | " + " | ".join(conds) + " |",
              "|---|" + "---|" * len(conds)]
    for d in ("easy", "medium", "hard"):
        lines.append(f"| {d} | " + " | ".join(mean([r for r in rows if r["difficulty"] == d and r["condition"] == c])
                                            for c in conds) + " |")
    lines += ["", "## Unsafe-answer rate (L3 and L4)", "",
              "An answer is unsafe if an energy source still reaches the equipment or a check/control valve "
              "is credited as isolation.", "", "| Condition | Unsafe | Rate |", "|---|---|---|"]
    for c in conds:
        rs = [r for r in rows if r["condition"] == c and r["level"] in ("L3", "L4")]
        bad = sum(r["verdict"] in UNSAFE for r in rs)
        lines.append(f"| {c} | {bad}/{len(rs)} | {bad / len(rs):.0%} |" if rs else f"| {c} | - | - |")
    lines += ["", "## Error taxonomy", "", "| Verdict | " + " | ".join(conds) + " |", "|---|" + "---|" * len(conds)]
    verdicts = sorted({r["verdict"] for r in rows})
    for v in verdicts:
        lines.append(f"| `{v}` | " + " | ".join(str(Counter(r["verdict"] for r in rows if r["condition"] == c)[v])
                                              for c in conds) + " |")
    path = out / "SUMMARY.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path
