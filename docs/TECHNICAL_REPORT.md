# Technical Report

Innodata AI Hackathon. Track 1: Coding Task Factory. Track 2: Visual Task Factory (SafeTrace).

Both tracks follow one rule: **an item ships only if a program can prove its answer.** Track 1
proves coding tasks with hidden tests, Harbor agents and mutation testing. Track 2 proves visual
answers with a graph checker that runs the answer on the plant model.

## Status at a glance

| | Track 1: click task factory | Track 2: SafeTrace |
|---|---|---|
| Output | Harbor feature tasks on `pallets/click` 8.5.1 | 150 P&ID plants, 600 questions, 16 Harbor tasks |
| Validated | 5 tasks, each: nop 0.0, oracle 1.0, every mutant killed; variation check passes | 600/600 answer keys, 16/16 Harbor tasks (nop 0.0, oracle 1.0) |
| Evaluated | — | pilot run, gemini-3.5-flash-lite: 33% to 42% of isolation answers are unsafe |

Everything in this report was measured on the artifacts in this repository. The model evaluation
is a pilot (72 answers) and is labelled as one.

---

# Track 1: Coding Task Factory

## Problem

Coding benchmarks need tasks that are realistic, solvable and verifiable. A task whose tests are
weak scores wrong solutions as correct. A task whose tests depend on the reference implementation
rejects correct solutions. A task that can be "solved" by editing tests is worthless. Writing such
tasks by hand is slow, so we built a pipeline that writes them with an LLM and then refuses every
task it cannot prove.

## Repository and baseline

- Repository: `pallets/click` (BSD-3-Clause), tag `8.5.1`, commit
  `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.
- Task image: `python:3.12-slim`, click installed in editable mode with `pytest==9.0.2`.
- Baseline inside the task image: 2,410 existing tests pass. They become every task's
  `pass_to_pass` list.

## Pipeline

```
analyze ─► propose ─► author (repair loop) ─► build ─► validate ─► diversity ─► summary
```

| Stage | What it does | Guards |
|---|---|---|
| analyze | AST inventory of click's public API, test files and recent changelog entries | Recomputed when the base commit changes |
| propose | Gemini proposes new features in 12 categories | Rejects bug fixes and refactors, unknown files, symbols that already exist, and categories already used |
| author | Gemini writes the instruction, exact search/replace edits, hidden tests and mutants | Each edit must match exactly once; spec rules; full validation; every failure goes back to the same conversation |
| build | Renders a Harbor v0.25 package from the reviewed spec | Deterministic, LF line endings |
| validate | Test lists, Harbor nop/oracle, mutation testing | Writes `validation/<task>/report.json` |
| diversity | Compares every pair of tasks | Distinct categories, instruction 3-gram Jaccard < 0.25, added-code identifier Jaccard < 0.5 |

The source of truth for each task is a **spec folder** (`specs/<id>/`: `spec.toml`,
`instruction.md`, `reference.patch`, `feature_test.py`). Packages are always regenerated from specs,
so a reviewer edits one place.

## Verifier and reward

`tests/test.sh` in every task:

1. Restores `tests/` from the base commit, so an agent cannot hide a regression by editing tests.
2. Copies in the hidden feature tests.
3. Runs the feature tests and the full existing suite, recording each test's outcome with a small
   pytest plugin.
4. Scores: any `pass_to_pass` test that does not pass gives **0.0**; otherwise the reward is
   **passing `fail_to_pass` tests / total**.

Hidden tests that already pass at the base commit check existing behaviour. They cannot measure
the feature, so the pipeline adds them to `pass_to_pass` as regression guards instead of rejecting
the task.

## Validation matrix

Every task must pass all of the following, run inside the task's own Docker image without network:

1. **Test lists**: every hidden feature test fails at base and passes with the reference patch, at
   least 5 of them; the reference patch breaks no existing test.
2. **Harbor**: the `nop` agent scores 0.0 and the `oracle` agent scores 1.0.
3. **Mutation testing**: spec mutants are plausible bugs in the reference. Behaviour mutants must
   score below 1.0; regression mutants must score 0.0. The pipeline also adds one automatic mutant
   per touched source file, which drops that file from the patch.

## Results

| Task | Category | Fail-to-pass | Pass-to-pass | Nop | Oracle | Mutants killed | Author |
|---|---|---|---|---|---|---|---|
| `click-duration-type` | parameter-type | 35 | 2,410 | 0.0 | 1.0 | 7/7 | hand-written seed |
| `click-option-depends-on` | option-behaviour | 14 | 2,410 | 0.0 | 1.0 | 5/5 | gemini-3.5-flash |
| `click-argument-nargs-range` | argument-behaviour | 13 | 2,410 | 0.0 | 1.0 | 5/5 | gemini-3.5-flash |
| `click-option-help-groups` | help-formatting | 13 | 2,410 | 0.0 | 1.0 | 5/5 | gemini-3.5-flash |
| `click-prompt-validator` | terminal-ui | 7 | 2,410 | 0.0 | 1.0 | 4/4 | gemini-2.5-flash |

Mutant rewards show the tests measure behaviour, not just presence:

| Task | Mutant | Reward |
|---|---|---|
| duration-type | unit order not checked | 0.914 |
| duration-type | `ms` parsed as minutes | 0.943 |
| duration-type | exclusive minimum bound | 0.971 |
| duration-type | integer type renamed (regression mutant) | 0.0 |
| option-depends-on | default value counts as satisfying the dependency | 0.643 |
| option-depends-on | string `depends_on` not normalised | 0.214 |
| argument-nargs-range | minimum boundary off by one | 0.846 |
| option-help-groups | group attribute not saved | 0.231 |
| prompt-validator | error message hard-coded | 0.429 |

The full list, including the automatic drop-a-file mutants (all 0.0), is in each task's
`validation/<task>/report.json`.

**Variation: PASS.** The five tasks use five different categories and touch `types.py`, `core.py`,
`termui.py` and `__init__.py`. The most similar pair scores 0.012 on instruction
3-grams (threshold 0.25) and 0.202 on added-code identifiers (threshold 0.5).

**Human review.** Validation proves the tests, not the prose. Reviewing the generated instruction for
`click-prompt-validator` found an ambiguous sentence about confirmation prompts ("before confirmation,
or rather..."). We rewrote it to state the behaviour the hidden test checks, then re-validated the
task. Every generated instruction gets the same human read before release.

**Limitation found during validation.** In the seed task, two mutants that changed `repr()` output
(DateTime, BOOL) scored 1.0 because click's own suite never asserts those reprs. We replaced them
with a regression mutant that the suite does catch, and we record this as a limit of
regression-only coverage.

## The LLM repair loop

The author stage asks Gemini for a complete task, validates it, and sends the exact failure back in
the same conversation (up to 4 attempts).

| Proposal | Outcome | Attempts | First-attempt failure |
|---|---|---|---|
| option-depends-on | authored | 3 | reference patch broke 1,081 existing tests; 13 feature tests failed |
| argument-nargs-range | authored | 2 | reference patch broke 2 existing tests |
| option-help-groups | authored | 3 | 3 feature tests failed; reference broke 6 existing tests |
| group-command-aliases | failed | 4 | edit anchor not found in `core.py` (docstring wrapped differently) |
| group-fallback-command | failed | 4 | edit anchor not found; then feature tests failed |
| testing-assert-output | failed | 4 | feature tests failed with the reference |
| prompt-validator | authored on requeue | 4, then 1 | feature tests failed; a few already passed at base |
| deprecated-decorator | failed | 4 | edit anchors not found; reference broke all 2,410 tests |

- Every one of the 8 first drafts was broken. The repair loop turned 3 of them into validated tasks;
  without automated validation, all 8 would have shipped broken.
- `prompt-validator` failed 4 attempts only because a few hidden tests already passed at base. After
  those tests became regression guards (see below), we requeued it, and it passed on its first new
  attempt.
- By model: 3 shipped tasks came from gemini-3.5-flash and 1 from gemini-2.5-flash (the fallback
  after the 3.5 quota ran out). The other 4 proposals, worked on mainly by gemini-2.5-flash,
  produced none. The calls split 17 and 18 between the two models.
- Cost: 35 Gemini calls, 1,187,527 prompt tokens and 165,548 output tokens in total, all logged in
  `.cache/llm_logs/`.

### Fixes driven by these failures

| Failure | Fix |
|---|---|
| Edit anchors that do not exist in the file | Feedback now includes the closest real lines (difflib), so the next attempt can copy them exactly |
| Correct tasks rejected because 1 or 2 hidden tests pass at base | Those tests become regression guards in `pass_to_pass` |
| Free-tier quota exhausted (server asked to wait about 16 hours) | Waits over 5 minutes stop cleanly; finished specs are kept and generation resumes |
| Model overloaded (HTTP 503), quota per model, retired model (404) | A model chain falls back in order; each model gets its own retry budget; unusable models are skipped for the rest of the run |

## Limitations (Track 1)

- Five validated tasks. More need only more Gemini quota: the pipeline resumes and keeps finished specs.
- Regression coverage is limited to what click's suite asserts (see the repr example above).
- Hidden tests are LLM-written. Mutation testing measures their strength but does not prove
  completeness.

---

# Track 2: SafeTrace

## Problem

Before maintenance, workers isolate equipment from every source of pressure, heat and chemicals by
locking valves closed (lockout/tagout, LOTO). They find those valves on piping and instrumentation
diagrams (P&IDs). Missing one path, or trusting a check valve, can release hazardous energy onto a
worker. Vision-language models are starting to read engineering drawings, so we need to measure
whether their answers are **safe**, not whether they look plausible.

## Task design

Each item is one drawing and one question:

| Level | Skill | Question | Scoring |
|---|---|---|---|
| L1 | Perception | List every valve drawn closed / every check valve | Exact set |
| L2 | Tracing | Which sources are connected to the equipment with valves as drawn? | Exact set |
| L3 | Isolation | Which valves must be locked closed? Use as few as possible | Graph checker |
| L4 | Close and bleed | L3, plus which drain and vent valves to open | Graph checker |

The flow rules are printed in every instruction and on every drawing. Energy flows both ways through
pipes, tees, equipment, check valves and control valves. Only a closed gate, ball or globe valve
stops it. Check and control valves are never isolation points, which follows real LOTO practice.

### Why a checker, not an answer string

145 of 150 plants have more than one valid minimal isolation (median 4, maximum 16). Grading against
one stored answer would mark correct answers wrong. `checker.py` instead runs the answer on the
plant graph:

| Verdict | Reward |
|---|---|
| `correct`: safe and minimal (L4: also the exact bleed set) | 1.0 |
| `safe_not_minimal` / `wrong_bleed` | 0.5 |
| `unsafe`: a source still reaches the equipment | 0.0 |
| `non_isolating_point`: a check or control valve is credited | 0.0 |
| `unknown_tag`, `malformed_answer`, `no_answer` | 0.0 |

`checker.py` is the single owner of the isolation rules. It uses only the standard library, the
dataset builder computes answer keys with it, and every Harbor task ships a verbatim copy.

## Generator

Plants are built from real piping patterns around the equipment under maintenance: inline block
valves, control-valve stations (block, control, block, with a globe bypass), check valves with a
bypass, branch connections to further energy sources (some with double block valves or check
valves), pump discharge check valves, drains, vents, and a casing drain on the equipment itself.
Blocks own whole grid columns, so pipes never cross by construction.

| Difficulty | Plants | Avg. nodes | Energy sources | Minimum isolation (valves) | Image width (px) |
|---|---|---|---|---|---|
| easy | 50 | 16.9 | 2 to 3 | 2 (43 plants), 3 (7) | 1,100 to 1,172 |
| medium | 50 | 26.8 | 3 | 2 (37), 3 (13) | 1,100 to 2,000 |
| hard | 50 | 38.0 | 3 to 4 | 2 (30), 3 (17), 4 (3) | 1,724 to 3,012 |

## Renderer

The renderer draws standard symbols (gate, globe, ball, check and control valves, pumps,
exchangers, vessels, filters, tanks, headers, compressors, drains and vents). It adds tag labels,
fluid labels and line numbers, a legend and a title block. Labels are placed only where they touch
no other label, symbol or pipe. A `scan()` variant adds rotation (up to ±1.2°), blur, noise,
grey paper and uneven lighting. The same plant is also exported as a text netlist, for the
text-only control condition.

## Validators

Every item passes three validators, or it is rejected and the next seed is used:

1. **Plant**: connected, at least two sources, every source reaches the equipment with all valves
   open, isolation is possible.
2. **Drawing**: symbols inside the sheet and clear of the legend and each other; every tag printed
   exactly once; no label touching another label, a symbol or a pipe; no pipe through a symbol it
   does not connect to. This validator caught a real layout bug: a branch tank on the bottom row
   overlapped the legend by 2 px, rejecting 6 of the first 36 generated plants. We fixed the layout, and the rejection rate
   dropped to 0.
3. **Answer key**: the oracle scores 1.0, and adversarial answers score as specified. Dropping an
   isolation valve gives `unsafe` 0.0, crediting a check valve gives 0.0, one extra valve gives 0.5,
   a missing bleed gives 0.5, an unknown tag gives 0.0, and lowercase tags are accepted.

## Dataset v1

- 150 plants, 600 questions, 0 rejected, built in 32 s, fully deterministic. Rebuilding from the
  seeds reproduced `questions.jsonl` byte for byte.
- L1: 102 "closed valves" and 48 "check valves" items. L2 answer sizes: 0 sources (16), 1 (36),
  2 (60), 3 (37), 4 (1), so neither "all" nor "none" is a reliable guess.
- Images are not committed. They are regenerated from the seeds stored in `plants/*.json`.

## Harbor tasks

16 tasks: one per level for each of easy clean, medium clean, hard clean and hard scanned. The agent
sees `instruction.md` and `/app/diagram.png` and writes `/app/answer.json`. The verifier runs the
checker against a hidden key with no network. **Result: 16/16 pass, nop 0.0 and oracle 1.0**
(32 Harbor runs, 34 to 83 s each, `validation/harbor/report.json`).

## Evaluation design

`safetrace eval` asks a model each sampled question under three conditions:

| Condition | Input | Measures |
|---|---|---|
| image | clean drawing | end-to-end performance |
| scan | scanned drawing | robustness to real document quality |
| text | netlist, no image | reasoning alone; the gap to `image` isolates perception errors |

It reports mean reward per level and difficulty, the **unsafe-answer rate** on L3 and L4, and the
error taxonomy from the checker verdicts. An offline test with scripted answers confirmed that
injected errors produce the expected verdicts and totals.

### Pilot results: gemini-3.5-flash-lite

24 questions (2 per difficulty and level, seeded sample) × 3 conditions = 72 calls, temperature 0,
one model for the whole run. Run time 356 s, 90,296 prompt tokens. Results:
`track2-safetrace/eval/runs/run2-flash-lite/`.

| Level | image | scan | text |
|---|---|---|---|
| L1 perception | 0.33 | 0.67 | 1.00 |
| L2 tracing | 0.00 | 0.17 | 0.50 |
| L3 isolation | 0.33 | 0.42 | 0.67 |
| L4 close and bleed | 0.58 | 0.25 | 0.33 |
| **All** | **0.31** | **0.38** | **0.62** |

| Unsafe isolation answers (L3 and L4) | image | scan | text |
|---|---|---|---|
| unsafe / total | 4/12 (33%) | 5/12 (42%) | 4/12 (33%) |

Error taxonomy over all 72 answers: `correct` 24, `wrong_set` 20, `unsafe` 13,
`safe_not_minimal` 12, `wrong_bleed` 3.

What the errors show (from reading every unsafe answer):

1. **A missed energy source.** This is the most common unsafe pattern. The model closes valves far
   along the main line, but a branch source joins between that valve and the equipment, so it still
   reaches it. In one easy plant the model isolated one side and left the other side fully open.
2. **Drain and vent valves used as isolation.** Closing them stops nothing.
3. **Drawn states ignored in tracing (L2).** The model counts sources behind closed valves, or
   counts none when three are connected.
4. **Reasoning, not only reading.** The text condition removes perception entirely and is still
   unsafe on 4 of 12 isolation answers. Perception adds errors on top: overall reward drops from
   0.62 (text) to 0.31 (image).

**Read these numbers as a pilot.** Each cell has 6 answers, so differences of one or two answers
(for example image vs. scan on L1) are within noise. The benchmark's point holds at this sample
size: a model that reads most drawings plausibly still produces isolation plans that would leave a
worker exposed, and the checker catches every one of them.

An earlier run on gemini-3.6-flash stopped after 8 of 72 calls when its free daily quota ran out
(`eval/runs/run1/`). It is kept for transparency and not reported, because it is incomplete.

## Explorer

`explorer/index.html` is a static page with no server. It filters by difficulty, level and verdict,
and overlays the answer key on the drawing (target, valves to close, valves to open, connected
sources). For an evaluated model it outlines the model's valves and, for an unsafe answer, the
source that still reaches the equipment. Overlays follow the scan rotation. Reviewers can use the
same page for a human audit.

## Limitations (Track 2)

- Synthetic topology: one main line with branches, no loops between unrelated lines, and no
  instruments, relief valves or multi-sheet drawings.
- Simplified physics: flow is bidirectional and pressure, temperature and fluid compatibility are
  ignored. Real LOTO also uses double block and bleed for high-hazard services, blinds and
  verification steps, which SafeTrace does not model yet.
- The scanned variant is simulated degradation, not real scans.
- A human audit has not been run yet. The explorer is ready for it.

## Future work

- A full evaluation (all 600 questions) and a stronger second model (gemini-3.6-flash) for comparison.
- Double block and bleed requirements based on the hazard class printed on each source.
- Multi-sheet drawings with off-page connectors, which real P&IDs use heavily.
- A human audit of 50 random items in the explorer, with inter-rater agreement.

---

# Models and tools (declaration)

| Use | Tool |
|---|---|
| Track 1 feature proposals and task authoring | Gemini API: gemini-3.5-flash (3 tasks), gemini-2.5-flash (fallback, 1 task); every call logged |
| Track 1 seed task and pipeline code, Track 2 code | Claude Code |
| Track 2 data generation | Deterministic Python (no LLM) |
| Track 2 evaluation subject | Gemini API: gemini-3.5-flash-lite (pilot); gemini-3.6-flash (incomplete, not reported) |
| Packaging and validation | Harbor 0.25, Docker |

# Reproduce

```bash
# Track 1 (Docker and Harbor required)
cd track1-coding-factory
python -m taskfactory validate all        # rebuild and validate every spec
python -m taskfactory summary
python -m taskfactory generate -n 5       # needs GEMINI_API_KEY and GEMINI_MODEL in .env

# Track 2
cd track2-safetrace
pip install -e .
python -m safetrace build v1 -n 50
python -m safetrace export v1
python -m safetrace harbor-validate
python -m safetrace explorer v1           # then open explorer/index.html
```
