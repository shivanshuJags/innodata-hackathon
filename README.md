# Innodata AI Hackathon

Two submissions built on a shared Harbor v0.25.x toolchain.

| Track | Project | Folder |
|---|---|---|
| 1. Coding Task Factory | Automated pipeline that generates feature-development task packages from `pallets/click` | [track1-coding-factory/](track1-coding-factory/) |
| 2. Visual Task Factory | **SafeTrace**: synthetic P&ID diagrams with safety-critical isolation questions and verifiable answers | [track2-safetrace/](track2-safetrace/) |

Read the **[technical report](docs/TECHNICAL_REPORT.md)** for the design, validation results and
limitations of both tracks.

## Baseline

- Repository: `pallets/click`
- Tag: `8.5.1`
- Commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- Baseline test run: 2356 passed, 102 skipped, 1 xfailed, 0 failed (local, Python 3.13)

## Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Docker (running)
- Git
- Harbor: `uv tool install "harbor==0.25.*"`

## Layout

```
track1-coding-factory/
  pipeline/     task generation pipeline
  tasks/        generated Harbor task packages
  validation/   nop/oracle runs, mutation testing, logs
track2-safetrace/
  safetrace/    generator, renderer, solver, validators
  datasets/     generated datasets (versioned by seed + config)
  harbor_tasks/ SafeTrace tasks exported in Harbor format
  eval/         model evaluation harness and results
  explorer/     web explorer for tasks and model answers
docs/           plan, technical explanation, submission material
vendor/         local clone of the starter repository (not committed)
```

## Models and tools used

Declared here as the rules require; updated as the work progresses.

- Gemini (free tier) via `gemini-cli` / Gemini API: evaluated model and coding agent
- Claude Code: development assistant
