"""Validation matrix for a built task package.

1. Test lists: feature tests fail at base and pass with the reference;
   the reference breaks no existing test.
2. Harbor: nop agent scores 0.0, oracle agent scores 1.0.
3. Mutation: every behaviour mutant scores below 1.0; every regression
   mutant scores 0.0. Automatic mutants drop one touched source file
   from the reference patch.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from taskfactory.config import VALIDATION_DIR, RepoProfile
from taskfactory.docker import run_runner
from taskfactory.spec import TaskSpec


def generate_lists(spec: TaskSpec, profile: RepoProfile, task_dir: Path) -> dict:
    result = run_runner(
        profile, "lists", task_dir,
        {"base_commit": profile.commit, "feature_test_path": spec.feature_test_path},
    )
    if result.get("fail_to_pass") is not None:
        for name in ("fail_to_pass", "pass_to_pass"):
            (task_dir / "tests" / f"{name}.json").write_text(
                json.dumps(result[name], indent=1) + "\n", newline="\n"
            )
    return result


def harbor_reward(task_dir: Path, agent: str, out_dir: Path) -> dict:
    jobs = out_dir / agent
    if jobs.exists():
        shutil.rmtree(jobs)
    started = time.time()
    proc = subprocess.run(
        ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", "1",
         "-o", str(jobs), "-y", "-q"],
        capture_output=True, text=True,
    )
    rewards = sorted(jobs.glob("*/*/verifier/reward.txt"))
    reward = float(rewards[-1].read_text().strip()) if rewards else None
    details_file = rewards[-1].parent / "reward_details.json" if rewards else None
    details = json.loads(details_file.read_text()) if details_file and details_file.exists() else {}
    return {
        "agent": agent,
        "reward": reward,
        "exit_code": proc.returncode,
        "seconds": round(time.time() - started, 1),
        "feature_passed": details.get("feature_passed"),
        "regression_failures": details.get("regression_failures"),
        "log_tail": "" if reward is not None else (proc.stdout[-1500:] + proc.stderr[-1500:]),
    }


def mutants_for(spec: TaskSpec) -> list[dict]:
    mutants = [
        {"name": m.name, "kind": m.kind, "path": m.path, "old": m.old, "new": m.new}
        for m in spec.mutants
    ]
    for path in spec.touched_source_files:
        mutants.append({"name": f"auto_drop:{path}", "kind": "behaviour", "exclude": path})
    return mutants


def judge_mutants(results: list[dict]) -> list[str]:
    problems = []
    for m in results:
        if m["status"] != "ran":
            problems.append(f"mutant {m['name']} {m['status']}")
        elif m["kind"] == "regression" and m["reward"] != 0.0:
            problems.append(f"regression mutant {m['name']} scored {m['reward']} (expected 0.0)")
        elif m["kind"] == "behaviour" and m["reward"] >= 1.0:
            problems.append(f"behaviour mutant {m['name']} survived with reward 1.0")
    return problems


def validate(
    spec: TaskSpec, profile: RepoProfile, task_dir: Path, harbor: bool = True
) -> dict:
    out = VALIDATION_DIR / spec.id
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "task": spec.id,
        "base_commit": profile.commit,
        "validated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    problems: list[str] = []

    lists = generate_lists(spec, profile, task_dir)
    report["lists"] = {
        "fail_to_pass": len(lists.get("fail_to_pass") or []),
        "pass_to_pass": len(lists.get("pass_to_pass") or []),
        "seconds": lists.get("seconds"),
    }
    if not lists.get("ok"):
        problems += lists.get("problems") or [f"{lists.get('stage')}: {lists.get('error')}"]
        report["lists"]["diagnostics"] = {
            k: lists.get(k) for k in (
                "error", "feature_failing_with_reference", "feature_passing_at_base",
                "regressions_caused_by_reference", "feature_log_with_reference",
                "regression_log_with_reference", "base_feature_log",
            ) if lists.get(k)
        }
    else:
        if harbor:
            runs = out / "runs"
            nop = harbor_reward(task_dir, "nop", runs)
            oracle = harbor_reward(task_dir, "oracle", runs)
            report["harbor"] = {"nop": nop, "oracle": oracle}
            if nop["reward"] != 0.0:
                problems.append(f"harbor nop reward {nop['reward']} (expected 0.0)")
            if oracle["reward"] != 1.0:
                problems.append(f"harbor oracle reward {oracle['reward']} (expected 1.0)")

        started = time.time()
        mut = run_runner(
            profile, "mutants", task_dir,
            {"base_commit": profile.commit, "mutants": mutants_for(spec)},
        )
        report["mutation"] = {
            "results": mut["mutants"],
            "killed": sum(1 for m in mut["mutants"] if m.get("status") == "ran" and m["reward"] < 1.0),
            "total": len(mut["mutants"]),
            "seconds": round(time.time() - started, 1),
        }
        problems += judge_mutants(mut["mutants"])

    report["problems"] = problems
    report["passed"] = not problems
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", newline="\n")
    return report
