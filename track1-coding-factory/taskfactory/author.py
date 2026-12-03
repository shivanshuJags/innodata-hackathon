"""Stage 2: author a full spec for a proposal, repairing it from validation feedback.

Loop: LLM writes instruction + edits + hidden tests + mutants -> edits become a
patch -> spec checks -> package -> in-container test lists -> full validation
(Harbor nop/oracle + mutants). Any failure is sent back to the same
conversation as concrete feedback, up to max_attempts.
"""

from __future__ import annotations

import json
import re
import shutil

from taskfactory import config, package
from taskfactory import spec as specmod
from taskfactory.config import RepoProfile
from taskfactory.llm import Conversation
from taskfactory.propose import load_proposals, save_proposals
from taskfactory.repo import Edit, EditError, patch_from_edits, read_files
from taskfactory.validate import validate

SYSTEM = """You are a senior maintainer of the Click library writing a benchmark task
for AI coding agents. You produce four things for one feature:

1. instruction_md: the ONLY text the agent will see. A precise, self-contained
   specification: public API (names, signatures, where it lives, exports),
   behaviour, every edge case, exact error messages, and compatibility notes.
   Everything the hidden tests check must be stated here. Do not mention the
   hidden tests or reveal the implementation.
2. edits: the reference implementation as search/replace edits on the files
   provided. Each `old` must be copied EXACTLY from the file (including
   indentation) and occur exactly once. For a new file use an empty `old`.
   Follow the repository's style: type hints, docstrings with
   `.. versionadded:: 8.6`, gettext `_()` for user-facing messages. Also add a
   CHANGES.md entry under a new "## Version 8.6.0" / "Unreleased" heading at the
   top of the file. Never edit files under tests/.
3. feature_test_py: hidden pytest tests (at least 12 test cases, parametrize is
   fine) that every correct implementation of the instruction passes, and that
   fail at the base commit. Use `import click` and the `runner` fixture
   (a click.testing.CliRunner) from the repository's conftest when invoking
   commands. Deterministic, no network, no sleeping, no reliance on dict order
   or terminal width unless set explicitly.
4. mutants: 3-6 small, plausible bugs, each a search/replace on a file AFTER the
   reference edits are applied. Each must change behaviour that the tests and
   instruction cover (kind "behaviour"). `old` must occur exactly once."""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "keywords": {"type": "ARRAY", "items": {"type": "STRING"}},
        "instruction_md": {"type": "STRING"},
        "edits": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"path": {"type": "STRING"}, "old": {"type": "STRING"},
                               "new": {"type": "STRING"}},
                "required": ["path", "old", "new"],
            },
        },
        "feature_test_py": {"type": "STRING"},
        "mutants": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {"name": {"type": "STRING"}, "path": {"type": "STRING"},
                               "old": {"type": "STRING"}, "new": {"type": "STRING"}},
                "required": ["name", "path", "old", "new"],
            },
        },
    },
    "required": ["title", "summary", "keywords", "instruction_md", "edits",
                 "feature_test_py", "mutants"],
}


def _context_files(profile: RepoProfile, proposal: dict) -> dict[str, str]:
    paths = list(dict.fromkeys(proposal["files_to_change"] + ["CHANGES.md", "tests/conftest.py"]))
    files = read_files(profile, paths)
    # CHANGES.md is long; the top is enough to anchor the new entry.
    if "CHANGES.md" in files:
        files["CHANGES.md"] = "\n".join(files["CHANGES.md"].split("\n")[:12]) + "\n...(truncated)\n"
    return files


def _first_prompt(proposal: dict, files: dict[str, str], feature_test_path: str) -> str:
    blocks = "\n\n".join(f"=== FILE: {p} ===\n{t}" for p, t in files.items())
    return (
        f"Feature proposal:\n{json.dumps(proposal, indent=1)}\n\n"
        f"The hidden tests will be saved as {feature_test_path}.\n\n"
        f"Repository files at the base commit:\n\n{blocks}"
    )


def _feedback_from_report(report: dict) -> str:
    lines = ["Validation failed. Fix the problems below and return the COMPLETE task again."]
    lines += [f"- {p}" for p in report["problems"]]
    diag = report.get("lists", {}).get("diagnostics", {})
    for key in ("error", "feature_log_with_reference", "regression_log_with_reference",
                "base_feature_log"):
        if diag.get(key):
            lines.append(f"\n{key}:\n{str(diag[key])[-3500:]}")
    for key in ("feature_failing_with_reference",
                "regressions_caused_by_reference"):
        if diag.get(key):
            lines.append(f"\n{key}: {diag[key][:30]}")
    for m in report.get("mutation", {}).get("results", []):
        if m.get("status") != "ran" or (m.get("kind") == "behaviour" and m.get("reward", 0) >= 1.0):
            lines.append(f"- mutant {m['name']}: {m.get('status')} reward={m.get('reward')} "
                         f"(strengthen the tests or fix the mutant)")
    if "harbor" in report:
        lines.append(f"- harbor: nop={report['harbor']['nop']['reward']} "
                     f"oracle={report['harbor']['oracle']['reward']}")
    return "\n".join(lines)


def author(profile: RepoProfile, proposal_id: str, max_attempts: int = 4) -> tuple[bool, str]:
    proposals = load_proposals()
    proposal = next((p for p in proposals if p["id"] == proposal_id), None)
    if proposal is None:
        raise SystemExit(f"unknown proposal {proposal_id}; run `taskfactory propose` first")

    short = re.sub(r"^click-", "", proposal["id"]).replace("-", "_")
    feature_test_path = f"tests/test_task_{short}.py"
    convo = Conversation(SYSTEM, SCHEMA, purpose=f"author-{proposal_id}", temperature=0.3)
    message = _first_prompt(proposal, _context_files(profile, proposal), feature_test_path)
    spec_dir = config.SPECS_DIR / proposal["id"]

    attempts_log = []
    for attempt in range(1, max_attempts + 1):
        print(f"  attempt {attempt}/{max_attempts} for {proposal_id}")
        answer = convo.ask(message)
        try:
            patch = patch_from_edits(profile, [Edit(**e) for e in answer["edits"]])
            spec = specmod.TaskSpec(
                id=proposal["id"],
                title=answer["title"],
                summary=answer["summary"],
                category=proposal["category"],
                difficulty=proposal["difficulty"],
                keywords=answer["keywords"][:8],
                feature_test_path=feature_test_path,
                instruction=answer["instruction_md"].rstrip() + "\n",
                patch=patch,
                feature_test=answer["feature_test_py"].rstrip() + "\n",
                mutants=[specmod.Mutant(kind="behaviour", **m) for m in answer["mutants"]],
                generated_by="gemini:" + "+".join(convo.models_used),
            )
            specmod.validate(spec)
        except (EditError, specmod.SpecError, TypeError, KeyError) as e:
            attempts_log.append({"attempt": attempt, "stage": "spec", "error": str(e)})
            message = f"Your answer could not be used: {e}\nReturn the COMPLETE task again."
            continue

        task_dir = package.build(spec, profile, config.TASKS_DIR)
        report = validate(spec, profile, task_dir)
        attempts_log.append({"attempt": attempt, "stage": "validate", "problems": report["problems"]})
        if report["passed"]:
            specmod.save(spec, spec_dir)
            _set_status(proposals, proposal_id, "authored", attempts_log, convo.usage)
            return True, proposal_id
        message = _feedback_from_report(report)

    # Keep the failed validation report as evidence, but no unvalidated package.
    shutil.rmtree(config.TASKS_DIR / proposal["id"], ignore_errors=True)
    _set_status(proposals, proposal_id, "failed", attempts_log, convo.usage)
    return False, proposal_id


def _set_status(proposals, pid, status, attempts, usage) -> None:
    for p in proposals:
        if p["id"] == pid:
            p.update(status=status, attempts=attempts, llm_usage=usage)
    save_proposals(proposals)
