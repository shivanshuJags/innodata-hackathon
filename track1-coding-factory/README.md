# Track 1: Coding Task Factory

`taskfactory` turns one real repository (`pallets/click` at tag `8.5.1`, commit
`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) into validated Harbor v0.25 feature
tasks.

## How it works

```
analyze ──► propose ──► author (repair loop) ──► build ──► validate ──► diversity ──► summary
 repo map    LLM ideas    LLM spec + feedback     Harbor     lists, nop/      variation   SUMMARY.md
             + screening                          package    oracle, mutants  check
```

| Stage | What it does | Automated checks |
|---|---|---|
| analyze | AST inventory of the public API, test files and recent changelog entries | Recomputed if the base commit changes |
| propose | Gemini proposes features; each one is screened | Rejects bug fixes and refactors, unknown files, symbols that already exist, and categories already used |
| author | Gemini writes the instruction, reference edits, hidden tests and mutants | Edits must match exactly once; spec rules; full validation; failures go back to Gemini as feedback (up to 4 attempts) |
| build | Renders the Harbor package from the spec | Deterministic, LF line endings |
| validate | The validation matrix below | Writes `validation/<task>/report.json` |
| diversity | Compares every pair of tasks | Different categories, instruction 3-gram similarity < 0.25, added-code identifier similarity < 0.5 |

### Validation matrix (every task)

1. **Test lists** (inside the task's own Docker image, no network): every hidden feature test
   fails at the base commit and passes with the reference patch (`fail_to_pass.json`). Every
   existing test that passes at base still passes (`pass_to_pass.json`).
2. **Harbor**: the `nop` agent scores 0.0 and the `oracle` agent scores 1.0.
3. **Mutation**: spec mutants are plausible bugs. Behaviour mutants must score below 1.0 and
   regression mutants must score 0.0. Automatic mutants drop one touched source file from the
   reference patch.

### Reward (`tests/test.sh`)

The verifier restores the original `tests/` from the base commit, so an agent can't hide a
regression by editing tests. It then runs the hidden feature tests and the full existing suite.

- Any `pass_to_pass` test not passing gives **0.0**.
- Otherwise the reward is **passing `fail_to_pass` tests / total**.

## Layout

```
taskfactory/      the pipeline (standard library only)
  container/      runner executed inside the task image
  templates/      verifier scripts copied into every package
specs/<id>/       reviewed source of truth per task
  spec.toml         metadata + mutants
  instruction.md    the only file the agent sees
  reference.patch   reference implementation
  feature_test.py   hidden feature tests
tasks/<id>/       generated Harbor packages
validation/       per-task reports, Harbor run logs, SUMMARY.md
```

## Usage

Requirements: Python 3.11+, Git, Docker (running), Harbor `0.25.*` on PATH.

```bash
pip install -e .                      # or run with: python -m taskfactory ...

# Rebuild and validate the existing specs (no LLM needed)
taskfactory validate all
taskfactory summary

# Generate new tasks with Gemini
cp .env.example .env                  # fill in GEMINI_API_KEY and GEMINI_MODEL
taskfactory llm-models                # choose a model for GEMINI_MODEL
taskfactory generate -n 5             # propose + author + validate until 5 tasks pass
```

Single stages: `taskfactory analyze`, `taskfactory propose -n 6`,
`taskfactory author <proposal-id>`, `taskfactory build <id>`, `taskfactory diversity`.

## Models and tools

- Gemini (via the Gemini API) proposes and authors specs. Every call is logged with token
  usage in `.cache/llm_logs/`, and each spec records `generated_by`.
- `click-duration-type` was written by hand with Claude Code as the seed example and
  pipeline reference.
- Harbor 0.25 for packaging and nop/oracle validation; Docker for isolated test runs.
