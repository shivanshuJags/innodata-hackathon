# Plan

## Track 1: Coding Task Factory (pallets/click @ 8.5.1)

Goal: one reusable pipeline that produces at least 5 substantively different feature tasks.

Each task package (Harbor v0.25.x):

```
task-NN/
  instruction.md        requirements (only file the agent sees)
  task.toml             metadata, repo, base_commit, license
  environment/Dockerfile  click at base_commit, deps installed
  solution/solve.sh     applies reference patch
  tests/test.sh         runs feature + regression tests, writes /logs/verifier/reward.txt
  tests/fail_to_pass.json, tests/pass_to_pass.json
```

Pipeline stages:

1. Repo analysis: map public API, modules, existing tests.
2. Feature proposal: candidate features that do not exist upstream; reject bug fixes and duplicates.
3. Spec + reference patch + feature tests (LLM-assisted, declared).
4. Validation matrix per task:
   - feature tests fail on base commit, pass with reference patch
   - full existing suite passes with reference patch (no regressions)
   - Harbor `nop` agent gives reward 0.0, `oracle` gives 1.0
   - mutation testing: mutated reference patches must be caught by feature tests
5. Diversity check: tasks touch different modules and behaviours.

## Track 2: SafeTrace (P&ID isolation benchmark)

1. Plant graph generator (seeded, config-driven difficulty)
2. Renderer: graph to P&ID image with standard symbols, optional scan degradation
3. Question templates L1 to L4 and graph-algorithm solver for ground truth
4. Validators: unique answer, drawing completeness, label collisions, human audit sample
5. Evaluation harness: image vs text-graph control, unsafe-answer rate, error taxonomy
6. Harbor export: image + instruction.md + test.sh that scores answer.json
7. Report and web explorer

## Open questions

- Confirm with organizers whether Track 2 also requires the repo + Harbor (we cover both either way).
- Submission deadline and format (deck template provided; finalists present Dec 20).
