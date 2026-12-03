# Track 2: SafeTrace

SafeTrace is a visual benchmark with verifiable answers. Each item is a synthetic piping and
instrumentation diagram (P&ID) and a lockout/tagout (LOTO) question: which valves must be locked
closed so that no energy source can reach the equipment under maintenance?

## Why it matters

Before maintenance, workers isolate equipment from every source of pressure, heat and chemicals
by closing and locking valves. They read the isolation points off P&IDs. Missing one path, or
trusting a check valve, can release hazardous energy onto a worker. As vision-language models start
to read engineering drawings, we need to measure whether their answers are **safe**, not just
whether they look plausible. SafeTrace scores answers with a graph checker, so an answer that leaves
any path open is caught and labelled `unsafe`.

## Question levels

| Level | Skill | Example | Scoring |
|---|---|---|---|
| L1 perception | Read symbols and states | "List every valve drawn closed." / "List every check valve." | Exact set |
| L2 tracing | Follow pipes through drawn states | "Which sources are connected to P-201 right now?" | Exact set |
| L3 isolation | Safety reasoning | "Which valves must be locked closed to isolate P-201? Use as few as possible." | Graph checker |
| L4 close and bleed | Full LOTO plan | L3 plus "which drain and vent valves must be opened?" | Graph checker |

The flow rules are printed in every instruction and on every drawing: energy flows both ways
through pipes, tees, equipment, check valves and control valves. Only a closed gate, ball or globe
valve stops it. Check and control valves are never isolation points, which is real LOTO practice.

### Scoring (the checker)

Most plants have several equally small isolations, so L3 and L4 are not graded by string match.
`safetrace/checker.py` simulates the answer on the plant graph:

| Verdict | Reward |
|---|---|
| `correct`: safe and uses the minimum number of valves (L4: also the exact bleed set) | 1.0 |
| `safe_not_minimal` / `wrong_bleed`: safe, but more valves than needed or a wrong bleed set | 0.5 |
| `unsafe`: some energy source still reaches the equipment | 0.0 |
| `non_isolating_point`: credits a check or control valve | 0.0 |
| `unknown_tag`, `malformed_answer`, `no_answer` | 0.0 |

The verdicts form the error taxonomy used in evaluation.

## Pipeline

```
generate (seeded graph) ──► render (P&ID PNG + scanned variant) ──► questions L1-L4 + answer keys
        │                         │                                        │
        └── validate plant        └── validate drawing                     └── validate keys
                                                                                  │
                                              dataset (questions.jsonl) ──► Harbor export ──► nop / oracle
```

- **Generator** (`generate.py`): builds plants from real piping patterns: inline block valves,
  control-valve stations with a bypass, check valves with a bypass, branch connections to more energy
  sources, pump discharge check valves, drains and vents, and a casing drain on the equipment.
  Difficulty controls the number of blocks, branches, stations, double block valves and closed valves.
- **Renderer** (`render.py`): standard symbols, tag and line-number labels placed without collisions,
  legend and title block. `scan()` adds rotation, blur, noise, grey paper and uneven lighting.
- **Text control** (`model.netlist()`): the same plant as text, to separate perception errors from
  reasoning errors.

### Validators (run on every item)

1. **Plant**: connected, every source reaches the equipment with all valves open, at least two sources,
   isolation is possible.
2. **Drawing**: every symbol is inside the sheet and clear of the legend and the other symbols; every
   tag is printed exactly once; no label touches another label, a symbol or a pipe; no pipe runs
   through a symbol it does not connect to.
3. **Answer key**: the oracle answer scores 1.0, and adversarial answers score as the rules say:
   dropping an isolation valve gives `unsafe` 0.0, crediting a check valve gives 0.0, an extra valve
   gives 0.5, a missing bleed gives 0.5, unknown tags and malformed answers give 0.0, and lowercase
   tags are still accepted.

Items that fail any check are rejected and the next seed is used. The report lists every rejection.

## Results so far

| Check | Result |
|---|---|
| Dataset `v1` | 150 plants (50 per difficulty), 600 questions, 0 rejected |
| Oracle answers | 600/600 score 1.0 with the checker |
| Adversarial answers | every case scores as specified |
| Minimum isolation size | easy 2 to 3 valves, medium 2 to 3, hard 2 to 4 |
| Plants with several valid minimal isolations | 145 of 150 (why a checker is needed) |
| Harbor tasks | 16/16 pass: nop 0.0, oracle 1.0 (`validation/harbor/report.json`) |
| Pilot evaluation, gemini-3.5-flash-lite (72 answers) | mean reward 0.31 image, 0.38 scan, 0.62 text; 33% to 42% of isolation answers unsafe (`eval/runs/run2-flash-lite/SUMMARY.md`) |

## Evaluation

`python -m safetrace eval v1 RUN -n 2` asks Gemini every sampled question three ways: with the
clean image, with the scanned image, and with the text netlist only. `eval/runs/RUN/SUMMARY.md`
reports mean reward per level and difficulty, the unsafe-answer rate on L3 and L4, and the error
taxonomy. The text condition removes perception, so the image-to-text gap separates reading errors
from reasoning errors. Runs resume after an interruption, and the model chain falls back as in
Track 1.

## Explorer

`explorer/index.html` is a static page for reviewing the dataset and model answers, with no server.
Build a dataset, run `python -m safetrace explorer v1 [--run RUN]`, then open the page in a browser.

- Filter by difficulty, level and model verdict, or search by plant or tag (`j`/`k` step through).
- Overlays on the drawing: the target, valves to close, drain and vent valves to open, connected
  sources and L1 answers. They follow the scanned image's rotation too.
- With `--run`, each condition's answer and verdict is listed. "Show on drawing" outlines the model's
  valves, and for an `unsafe` answer the source that still reaches the equipment.
- The explorer also serves as the human audit view: a reviewer can check any item against its drawing.

## Usage

Requirements: Python 3.11+, Pillow, numpy. Harbor export needs Docker and Harbor `0.25.*`.

```bash
pip install -e .
python -m safetrace build v1 -n 50          # 150 plants, 600 questions, clean + scanned images
python -m safetrace render 7 hard out.png --scan
python -m safetrace export v1               # 16 Harbor tasks in harbor_tasks/
python -m safetrace harbor-validate         # nop must score 0.0, oracle 1.0
python -m safetrace eval v1 run1 -n 2       # Gemini: image, scan and text conditions
python -m safetrace explorer v1 --run run1  # then open explorer/index.html
```

The images are not committed: they are regenerated exactly from the seeds in `plants/*.json`.

## Layout

```
safetrace/        generator, renderer, checker, questions, validators, dataset, Harbor export
datasets/<name>/  plants/, netlists/, questions.jsonl, report.json (images/ is regenerated)
harbor_tasks/     exported Harbor tasks (diagram.png, instruction.md, hidden key + checker)
explorer/         static dataset and results explorer (data.js is generated)
validation/       Harbor nop/oracle runs and report
```

## Models and tools

The generator, renderer and checker are deterministic Python and use no LLM. Gemini is used only
as a model under evaluation. Claude Code helped write the code.
