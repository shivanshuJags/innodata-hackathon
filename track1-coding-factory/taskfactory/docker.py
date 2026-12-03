"""Docker helpers: build the shared environment image and run the in-container runner."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from taskfactory.config import CONTAINER_DIR, RepoProfile
from taskfactory.package import render_dockerfile


def ensure_image(profile: RepoProfile) -> str:
    """Build the environment image once per base commit; tasks share it."""
    exists = subprocess.run(
        ["docker", "image", "inspect", profile.image], capture_output=True
    ).returncode == 0
    if not exists:
        with tempfile.TemporaryDirectory() as ctx:
            (Path(ctx) / "Dockerfile").write_text(render_dockerfile(profile), newline="\n")
            subprocess.run(["docker", "build", "-q", "-t", profile.image, ctx], check=True)
    return profile.image


def run_runner(
    profile: RepoProfile,
    command: str,
    task_dir: Path,
    payload: dict | None = None,
    timeout: int = 1800,
) -> dict:
    """Run taskfactory/container/runner.py inside the task image with no network.

    The task's tests/ and solution/ are mounted read-only; results come back as JSON.
    """
    image = ensure_image(profile)
    with tempfile.TemporaryDirectory() as io_dir:
        io = Path(io_dir)
        (io / "payload.json").write_text(json.dumps(payload or {}))
        args = [
            "docker", "run", "--rm", "--network", "none",
            "-v", f"{task_dir / 'tests'}:/tests:ro",
            "-v", f"{task_dir / 'solution'}:/solution:ro",
            "-v", f"{CONTAINER_DIR}:/factory:ro",
            "-v", f"{io}:/io",
            image, "python", "/factory/runner.py", command,
        ]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        out_file = io / "result.json"
        if not out_file.exists():
            raise RuntimeError(
                f"runner '{command}' produced no result (exit {proc.returncode}):\n"
                f"{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"
            )
        return json.loads(out_file.read_text())
