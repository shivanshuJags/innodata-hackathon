"""Export dataset questions as Harbor v0.25 tasks and validate them with nop and oracle agents.

Each task: the agent sees instruction.md and /app/diagram.png, writes /app/answer.json.
The verifier runs the dataset's own checker.py against a hidden key in tests/.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

from safetrace.dataset import DATASETS, ROOT, load_questions
from safetrace.questions import instruction

TASKS_DIR = ROOT / "harbor_tasks"
CHECKER = Path(__file__).with_name("checker.py")
NAMESPACE = "innodata-hackathon"

DOCKERFILE = """FROM python:3.12-slim
WORKDIR /app
COPY diagram.png /app/diagram.png
"""

TEST_SH = """#!/bin/bash
set -uo pipefail
mkdir -p /logs/verifier
python3 /tests/checker.py /tests/key.json /app/answer.json /logs/verifier
"""


def task_toml(q: dict, variant: str) -> str:
    return f"""schema_version = "1.4"
artifacts = []

[task]
name = "{NAMESPACE}/safetrace-{q['id']}-{variant}"
version = "1.0.0"
description = "Read a synthetic P&ID image and answer a lockout/tagout isolation question ({q['level']})."
keywords = ["vision", "p&id", "lockout-tagout", "isolation", "{q['level'].lower()}", "{q['difficulty']}"]
[[task.authors]]
name = "Innodata hackathon team"

[metadata]
benchmark = "SafeTrace"
plant = "{q['plant']}"
level = "{q['level']}"
difficulty = "{q['difficulty']}"
image_variant = "{variant}"
answer_checking = "graph checker (any safe minimal isolation is accepted)"
generated_by = "safetrace deterministic generator (no LLM)"

[verifier]
timeout_sec = 120.0
environment_mode = "shared"
network_mode = "no-network"
collect = []

[verifier.env]

[agent]
timeout_sec = 900.0

[environment]
network_mode = "public"
build_timeout_sec = 600.0
os = "linux"
mcp_servers = []

[environment.env]

[solution.env]
"""


def export_task(dataset: str, q: dict, variant: str) -> Path:
    task = TASKS_DIR / f"safetrace-{q['id']}-{variant}"
    if task.exists():
        shutil.rmtree(task)
    for sub in ("environment", "solution", "tests"):
        (task / sub).mkdir(parents=True)

    def write(rel: str, text: str) -> None:
        (task / rel).write_text(text, encoding="utf-8", newline="\n")

    suffix = "-scan" if variant == "scan" else ""
    shutil.copyfile(DATASETS / dataset / "images" / f"{q['plant']}{suffix}.png", task / "environment" / "diagram.png")
    write("instruction.md", instruction(q, "/app/diagram.png", "/app/answer.json"))
    write("task.toml", task_toml(q, variant))
    write("environment/Dockerfile", DOCKERFILE)
    write("solution/solve.sh", "#!/bin/bash\nset -euo pipefail\ncat > /app/answer.json <<'EOF'\n"
          + json.dumps(q["oracle"]) + "\nEOF\n")
    write("tests/test.sh", TEST_SH)
    write("tests/key.json", json.dumps(q["key"], indent=1))
    write("tests/checker.py", CHECKER.read_text(encoding="utf-8"))
    return task


def select(questions: list[dict]) -> list[tuple[dict, str]]:
    """One task per level for each of: easy clean, medium clean, hard clean, hard scanned."""
    picks, used = [], set()
    for level in ("L1", "L2", "L3", "L4"):
        for difficulty, variant in (("easy", "clean"), ("medium", "clean"), ("hard", "clean"), ("hard", "scan")):
            pool = [q for q in questions
                    if q["level"] == level and q["difficulty"] == difficulty and q["id"] not in used]
            # prefer non-trivial items: L2 with at least one connected source, isolations needing more valves
            pool.sort(key=lambda q: (level == "L2" and not q["oracle"]["sources"],
                                     -q["key"].get("min_size", 0), q["id"]))
            picks.append((pool[0], variant))
            used.add(pool[0]["id"])
    return picks


def export(dataset: str) -> list[Path]:
    if TASKS_DIR.exists():
        shutil.rmtree(TASKS_DIR)
    return [export_task(dataset, q, v) for q, v in select(load_questions(dataset))]


def harbor_reward(task: Path, agent: str, out: Path) -> dict:
    jobs = out / task.name / agent
    if jobs.exists():
        shutil.rmtree(jobs)
    started = time.time()
    proc = subprocess.run(["harbor", "run", "-p", str(task), "-a", agent, "-k", "1", "-o", str(jobs), "-y", "-q"],
                          capture_output=True, text=True)
    rewards = sorted(jobs.glob("*/*/verifier/reward.txt"))
    reward = float(rewards[-1].read_text().strip()) if rewards else None
    return {"agent": agent, "reward": reward, "exit_code": proc.returncode,
            "seconds": round(time.time() - started, 1),
            "log_tail": "" if reward is not None else (proc.stdout[-800:] + proc.stderr[-800:])}


def validate_tasks(out: Path) -> dict:
    results = []
    for task in sorted(p for p in TASKS_DIR.iterdir() if (p / "task.toml").exists()):
        nop, oracle = harbor_reward(task, "nop", out), harbor_reward(task, "oracle", out)
        ok = nop["reward"] == 0.0 and oracle["reward"] == 1.0
        results.append({"task": task.name, "nop": nop, "oracle": oracle, "passed": ok})
        print(f"[{'PASS' if ok else 'FAIL'}] {task.name}: nop={nop['reward']} oracle={oracle['reward']}", flush=True)
    report = {"tasks": len(results), "passed": sum(r["passed"] for r in results), "results": results}
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report
