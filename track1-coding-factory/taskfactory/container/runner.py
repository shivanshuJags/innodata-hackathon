"""Runs inside the task image (no network). Invoked by taskfactory.docker.run_runner.

Mounts: /app repo at base commit, /tests and /solution of the task (read-only),
/io with payload.json in and result.json out.

Commands:
  lists    run base and reference, derive fail_to_pass / pass_to_pass
  mutants  apply reference + one mutant at a time, score with the real verifier
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

APP = Path("/app")
IO = Path("/io")
ENV = {**os.environ, "PYTHONPATH": "/tests", "PYTHONDONTWRITEBYTECODE": "1"}


def sh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=APP, capture_output=True, text=True, check=check, env=ENV)


def reset(base_commit: str) -> None:
    sh("git", "reset", "--quiet", "--hard", base_commit)
    sh("git", "clean", "-fdq")


def pytest(results: str, *targets: str) -> tuple[dict, str]:
    path = f"/tmp/{results}.json"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "collect_results", "-p", "no:cacheprovider",
         "-q", "-rfE", *targets],
        cwd=APP, capture_output=True, text=True, env={**ENV, "HARBOR_RESULTS_PATH": path},
    )
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        data = {}
    return data, proc.stdout[-6000:] + proc.stderr[-2000:]


def install_feature_test(feature_test_path: str) -> None:
    dest = APP / feature_test_path
    dest.write_text((Path("/tests") / dest.name).read_text())


def cmd_lists(payload: dict) -> dict:
    base, ftest = payload["base_commit"], payload["feature_test_path"]
    started = time.time()

    reset(base)
    install_feature_test(ftest)
    base_reg, _ = pytest("base_reg", "tests", f"--ignore={ftest}")
    base_feat, base_feat_log = pytest("base_feat", ftest)

    reset(base)
    applied = sh("git", "apply", "/solution/feature.patch", check=False)
    if applied.returncode != 0:
        return {"ok": False, "stage": "apply_patch", "error": applied.stderr[-3000:]}
    install_feature_test(ftest)
    ref_reg, ref_reg_log = pytest("ref_reg", "tests", f"--ignore={ftest}")
    ref_feat, ref_feat_log = pytest("ref_feat", ftest)

    p2p = sorted(t for t, o in base_reg.items() if o == "passed" and ref_reg.get(t) == "passed")
    # Hidden tests that already pass at base check existing behaviour the feature must keep.
    # They cannot measure the feature, so they guard against regressions instead of failing the spec.
    feature_guards = sorted(t for t, o in base_feat.items() if o == "passed" and ref_feat.get(t) == "passed")
    p2p = sorted(p2p + feature_guards)
    broken = sorted(t for t, o in base_reg.items() if o == "passed" and ref_reg.get(t) != "passed")
    f2p = sorted(t for t, o in ref_feat.items() if o == "passed" and base_feat.get(t) != "passed")
    ref_failing = sorted(t for t, o in ref_feat.items() if o != "passed")
    base_passing = sorted(t for t, o in base_feat.items() if o == "passed")

    problems = []
    if not ref_feat:
        problems.append("feature tests could not be collected with the reference patch")
    if ref_failing:
        problems.append(f"{len(ref_failing)} feature tests fail with the reference patch")
    if broken:
        problems.append(f"reference patch breaks {len(broken)} existing tests")
    if len(f2p) < 5:
        problems.append(f"only {len(f2p)} fail-to-pass tests (need at least 5)")

    return {
        "ok": not problems,
        "problems": problems,
        "fail_to_pass": f2p,
        "pass_to_pass": p2p,
        "regressions_caused_by_reference": broken,
        "feature_failing_with_reference": ref_failing,
        "feature_passing_at_base": base_passing,
        "feature_guards": feature_guards,
        "feature_log_with_reference": ref_feat_log if ref_failing or not ref_feat else "",
        "regression_log_with_reference": ref_reg_log if broken else "",
        "base_feature_log": base_feat_log[-1500:] if base_passing else "",
        "seconds": round(time.time() - started, 1),
    }


def cmd_mutants(payload: dict) -> dict:
    base = payload["base_commit"]
    out = []
    for m in payload["mutants"]:
        reset(base)
        if "exclude" in m:
            # Automatic mutant: the reference patch without one file's changes.
            sh("git", "apply", f"--exclude={m['exclude']}", "/solution/feature.patch")
        else:
            sh("git", "apply", "/solution/feature.patch")
            file = APP / m["path"]
            text = file.read_text() if file.exists() else ""
            count = text.count(m["old"])
            if count != 1:
                out.append({"name": m["name"], "kind": m.get("kind", "behaviour"),
                            "status": "not_applied", "reason": f"'old' found {count} times"})
                continue
            file.write_text(text.replace(m["old"], m["new"], 1))
        subprocess.run(["bash", "/tests/test.sh"], cwd=APP, capture_output=True, env=ENV)
        try:
            d = json.loads(Path("/logs/verifier/reward_details.json").read_text())
        except (OSError, ValueError):
            out.append({"name": m["name"], "kind": m.get("kind", "behaviour"),
                        "status": "verifier_error"})
            continue
        out.append({
            "name": m["name"], "kind": m.get("kind", "behaviour"), "status": "ran",
            "reward": d["reward"], "feature_passed": d["feature_passed"],
            "feature_total": d["feature_total"], "regression_failures": d["regression_failures"],
        })
    return {"ok": True, "mutants": out}


def main() -> None:
    command = sys.argv[1]
    payload = json.loads((IO / "payload.json").read_text())
    result = {"lists": cmd_lists, "mutants": cmd_mutants}[command](payload)
    (IO / "result.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
