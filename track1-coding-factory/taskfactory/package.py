"""Render a Harbor v0.25 task package from a TaskSpec."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from string import Template

from taskfactory.config import TASK_AUTHOR, TASK_NAMESPACE, TEMPLATES_DIR, RepoProfile
from taskfactory.spec import TaskSpec


def render_dockerfile(profile: RepoProfile) -> str:
    packages = " ".join(profile.system_packages)
    return f"""FROM {profile.base_image}

RUN apt-get update \\
    && apt-get install -y --no-install-recommends {packages} \\
    && rm -rf /var/lib/apt/lists/*

ARG BASE_COMMIT={profile.commit}

RUN git clone {profile.url} /app \\
    && cd /app \\
    && git checkout --quiet "${{BASE_COMMIT}}" \\
    && git config --global --add safe.directory /app

WORKDIR /app

RUN {profile.install_command}
"""


def _toml_list(items: list[str]) -> str:
    return "[" + ", ".join(json.dumps(i) for i in items) + "]"


def render_task_toml(spec: TaskSpec, profile: RepoProfile) -> str:
    return f"""schema_version = "1.4"
artifacts = []

[task]
name = "{TASK_NAMESPACE}/{spec.id}"
version = "1.0.0"
description = {json.dumps(spec.summary)}
keywords = {_toml_list(spec.keywords)}
[[task.authors]]
name = "{TASK_AUTHOR}"

[metadata]
title = {json.dumps(spec.title)}
repository = "{profile.url.removesuffix('.git')}"
base_tag = "{profile.tag}"
base_commit = "{profile.commit}"
license = "{profile.license}"
language = "{profile.language}"
test_runner = "{profile.test_runner}"
task_type = "feature"
category = {json.dumps(spec.category)}
difficulty = "{spec.difficulty}"
touched_files = {_toml_list(spec.touched_files)}
feature_test_file = "{spec.feature_test_path}"
generated_by = {json.dumps(spec.generated_by)}

[verifier]
timeout_sec = 900.0
environment_mode = "shared"
network_mode = "no-network"
collect = []

[verifier.env]

[agent]
timeout_sec = 1800.0

[environment]
network_mode = "public"
build_timeout_sec = 900.0
os = "linux"
mcp_servers = []

[environment.env]

[solution.env]
"""


SOLVE_SH = """#!/bin/bash
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/feature.patch
"""


def build(spec: TaskSpec, profile: RepoProfile, out_dir: Path) -> Path:
    """Write the package. Test lists are added by validation, never carried over."""
    task = out_dir / spec.id
    if task.exists():
        shutil.rmtree(task)
    for sub in ("environment", "solution", "tests"):
        (task / sub).mkdir(parents=True)

    def write(rel: str, text: str) -> None:
        (task / rel).write_text(text, encoding="utf-8", newline="\n")

    write("instruction.md", spec.instruction)
    write("task.toml", render_task_toml(spec, profile))
    write("environment/Dockerfile", render_dockerfile(profile))
    write("solution/solve.sh", SOLVE_SH)
    write("solution/feature.patch", spec.patch)
    write(f"tests/{Path(spec.feature_test_path).name}", spec.feature_test)
    test_sh = Template((TEMPLATES_DIR / "test.sh").read_text()).substitute(
        task_id=spec.id,
        base_commit=profile.commit,
        feature_test_path=spec.feature_test_path,
        test_dir=profile.test_dir,
    )
    write("tests/test.sh", test_sh)
    for helper in ("collect_results.py", "compute_reward.py"):
        write(f"tests/{helper}", (TEMPLATES_DIR / helper).read_text())
    return task
