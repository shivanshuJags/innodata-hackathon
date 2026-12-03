#!/bin/bash
# Verifier for ${task_id}.
# 1. Restore the repository's original tests so edits to them cannot hide regressions.
# 2. Run the hidden feature tests and the existing suite, recording per-test outcomes.
# 3. Compute the reward from fail_to_pass.json and pass_to_pass.json:
#    any regression -> 0.0, otherwise the fraction of feature tests that pass.
set -u

BASE_COMMIT=${base_commit}
FEATURE_TEST=${feature_test_path}
LOGS=/logs/verifier

mkdir -p "$$LOGS"
cd /app

git checkout --quiet "$$BASE_COMMIT" -- ${test_dir}
cp "/tests/$$(basename "$$FEATURE_TEST")" "$$FEATURE_TEST"

export PYTHONPATH="/tests$${PYTHONPATH:+:$$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1

HARBOR_RESULTS_PATH="$$LOGS/feature_results.json" \
  python -m pytest -p collect_results -p no:cacheprovider -rA "$$FEATURE_TEST" \
  > "$$LOGS/feature_stdout.txt" 2>&1

HARBOR_RESULTS_PATH="$$LOGS/regression_results.json" \
  python -m pytest -p collect_results -p no:cacheprovider -q ${test_dir} --ignore="$$FEATURE_TEST" \
  > "$$LOGS/regression_stdout.txt" 2>&1

python /tests/compute_reward.py /tests "$$LOGS" || echo 0 > "$$LOGS/reward.txt"
