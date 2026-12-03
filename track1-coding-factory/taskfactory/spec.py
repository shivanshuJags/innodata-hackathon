"""Task specs: the reviewed source of truth that packages are built from.

A spec is a folder:

    specs/<id>/
      spec.toml        metadata and mutants
      instruction.md   requirements shown to the evaluated agent
      reference.patch  reference implementation (git diff against base commit)
      feature_test.py  hidden feature tests
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DIFFICULTIES = {"easy", "medium", "hard"}


class SpecError(ValueError):
    pass


@dataclass
class Mutant:
    name: str
    path: str
    old: str
    new: str
    kind: str = "behaviour"  # "behaviour" or "regression"


@dataclass
class TaskSpec:
    id: str
    title: str
    summary: str
    category: str
    difficulty: str
    keywords: list[str]
    feature_test_path: str
    instruction: str
    patch: str
    feature_test: str
    mutants: list[Mutant] = field(default_factory=list)
    generated_by: str = "manual"
    directory: Path | None = None

    @property
    def touched_files(self) -> list[str]:
        return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", self.patch, re.MULTILINE)))

    @property
    def touched_source_files(self) -> list[str]:
        return [p for p in self.touched_files if p.startswith("src/")]


def _toml_str(value: str) -> str:
    # A multi-line literal keeps code readable and round-trips exactly when the
    # value ends with a newline (TOML drops only the newline after the opener).
    if value.endswith("\n") and "'''" not in value and "\r" not in value:
        return "'''\n" + value + "'''"
    # A JSON string is also a valid TOML basic string.
    return json.dumps(value, ensure_ascii=False)


def validate(spec: TaskSpec) -> None:
    problems = []
    if not ID_RE.match(spec.id):
        problems.append(f"id {spec.id!r} must be lowercase words joined by '-'")
    if spec.difficulty not in DIFFICULTIES:
        problems.append(f"difficulty must be one of {sorted(DIFFICULTIES)}")
    if not spec.feature_test_path.startswith("tests/test_task_"):
        problems.append("feature_test_path must look like tests/test_task_<name>.py")
    if not spec.patch.strip().startswith("diff --git"):
        problems.append("reference.patch is not a git diff")
    if not spec.touched_source_files:
        problems.append("reference patch changes no file under src/")
    if any(p.startswith("tests/") for p in spec.touched_files):
        problems.append("reference patch must not edit tests/ (feature tests are hidden)")
    if "def test_" not in spec.feature_test:
        problems.append("feature_test.py contains no tests")
    if len(spec.instruction.strip()) < 200:
        problems.append("instruction.md is too short to be a clear specification")
    names = [m.name for m in spec.mutants]
    if len(names) != len(set(names)):
        problems.append("mutant names must be unique")
    if problems:
        raise SpecError(f"spec {spec.id}: " + "; ".join(problems))


def load(directory: Path) -> TaskSpec:
    directory = Path(directory)
    meta = tomllib.loads((directory / "spec.toml").read_text(encoding="utf-8"))
    spec = TaskSpec(
        id=meta["id"],
        title=meta["title"],
        summary=meta["summary"],
        category=meta["category"],
        difficulty=meta["difficulty"],
        keywords=list(meta.get("keywords", [])),
        feature_test_path=meta["feature_test_path"],
        generated_by=meta.get("generated_by", "manual"),
        instruction=(directory / "instruction.md").read_text(encoding="utf-8"),
        patch=(directory / "reference.patch").read_text(encoding="utf-8"),
        feature_test=(directory / "feature_test.py").read_text(encoding="utf-8"),
        mutants=[Mutant(**m) for m in meta.get("mutants", [])],
        directory=directory,
    )
    validate(spec)
    return spec


def save(spec: TaskSpec, directory: Path) -> None:
    validate(spec)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        f"id = {_toml_str(spec.id)}",
        f"title = {_toml_str(spec.title)}",
        f"summary = {_toml_str(spec.summary)}",
        f"category = {_toml_str(spec.category)}",
        f"difficulty = {_toml_str(spec.difficulty)}",
        "keywords = [" + ", ".join(_toml_str(k) for k in spec.keywords) + "]",
        f"feature_test_path = {_toml_str(spec.feature_test_path)}",
        f"generated_by = {_toml_str(spec.generated_by)}",
    ]
    for m in spec.mutants:
        lines += [
            "",
            "[[mutants]]",
            f"name = {_toml_str(m.name)}",
            f"kind = {_toml_str(m.kind)}",
            f"path = {_toml_str(m.path)}",
            f"old = {_toml_str(m.old)}",
            f"new = {_toml_str(m.new)}",
        ]
    write = lambda name, text: (directory / name).write_text(text, encoding="utf-8", newline="\n")
    write("spec.toml", "\n".join(lines) + "\n")
    write("instruction.md", spec.instruction)
    write("reference.patch", spec.patch)
    write("feature_test.py", spec.feature_test)
    spec.directory = directory
