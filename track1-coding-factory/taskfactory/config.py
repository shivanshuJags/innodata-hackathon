"""Repository profiles and project paths."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPECS_DIR = ROOT / "specs"
TASKS_DIR = ROOT / "tasks"
VALIDATION_DIR = ROOT / "validation"
CACHE_DIR = ROOT / ".cache"
PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
CONTAINER_DIR = PACKAGE_DIR / "container"

TASK_NAMESPACE = "innodata-hackathon"
TASK_AUTHOR = "Innodata Hackathon Team"


@dataclass(frozen=True)
class RepoProfile:
    """Everything needed to build and test one starter repository."""

    name: str
    url: str
    tag: str
    commit: str
    license: str
    language: str
    test_runner: str
    base_image: str
    system_packages: tuple[str, ...]
    install_command: str
    test_dir: str
    source_dir: str

    @property
    def image(self) -> str:
        return f"taskfactory-{self.name}:{self.commit[:12]}"

    @property
    def clone_dir(self) -> Path:
        return CACHE_DIR / "repos" / self.name


CLICK = RepoProfile(
    name="click",
    url="https://github.com/pallets/click.git",
    tag="8.5.1",
    commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
    license="BSD-3-Clause",
    language="python",
    test_runner="pytest",
    base_image="python:3.12-slim",
    system_packages=("git",),
    # pytest is pinned to the version in click's own uv.lock.
    install_command="pip install --no-cache-dir -e . pytest==9.0.2",
    test_dir="tests",
    source_dir="src/click",
)

PROFILES = {CLICK.name: CLICK}
DEFAULT_PROFILE = CLICK
