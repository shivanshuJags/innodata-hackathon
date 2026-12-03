"""Compute the task reward from recorded pytest outcomes.

Rules:
- Any test in pass_to_pass.json that does not pass -> reward 0.0. This includes hidden
  feature-file tests that already passed at the base commit (existing behaviour guards).
- Otherwise reward = passing fail_to_pass tests / total fail_to_pass tests.
A test missing from the results (for example a collection error) counts as failing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def load(path: Path) -> dict[str, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main(tests_dir: str, logs_dir: str) -> None:
    tests = Path(tests_dir)
    logs = Path(logs_dir)
    fail_to_pass = json.loads((tests / "fail_to_pass.json").read_text())
    pass_to_pass = json.loads((tests / "pass_to_pass.json").read_text())
    feature = load(logs / "feature_results.json")
    regression = load(logs / "regression_results.json")

    outcomes = {**feature, **regression}  # node ids are unique per file, so they never clash
    regressions = [t for t in pass_to_pass if outcomes.get(t) != "passed"]
    feature_passed = [t for t in fail_to_pass if feature.get(t) == "passed"]

    if regressions:
        reward = 0.0
    else:
        reward = len(feature_passed) / len(fail_to_pass)

    details = {
        "reward": reward,
        "feature_passed": len(feature_passed),
        "feature_total": len(fail_to_pass),
        "regression_failures": len(regressions),
        "regression_total": len(pass_to_pass),
        "failed_feature_tests": sorted(set(fail_to_pass) - set(feature_passed)),
        "failed_regression_tests": regressions[:50],
    }
    (logs / "reward_details.json").write_text(json.dumps(details, indent=1))
    (logs / "reward.txt").write_text(f"{reward}\n")
    print(json.dumps({k: v for k, v in details.items() if not k.startswith("failed_")}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
