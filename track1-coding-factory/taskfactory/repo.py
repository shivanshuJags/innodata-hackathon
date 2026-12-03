"""Local clone of the starter repository and helpers for producing patches."""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from taskfactory.config import RepoProfile


class EditError(ValueError):
    pass


@dataclass
class Edit:
    path: str
    old: str
    new: str


def git(*args: str, cwd: Path, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def ensure_clone(profile: RepoProfile) -> Path:
    """Clone the repository once, with LF line endings, and verify the base commit."""
    path = profile.clone_dir
    if not (path / ".git").exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "-c", "core.autocrlf=false", "clone", "--quiet", profile.url, str(path)],
            check=True,
        )
        git("config", "core.autocrlf", "false", cwd=path)
    git("cat-file", "-e", f"{profile.commit}^{{commit}}", cwd=path)
    return path


@contextlib.contextmanager
def worktree(profile: RepoProfile) -> Iterator[Path]:
    """A throwaway checkout of the base commit."""
    clone = ensure_clone(profile)
    tmp = Path(tempfile.mkdtemp(prefix=f"tf-{profile.name}-"))
    target = tmp / "repo"
    git("worktree", "add", "--detach", "--quiet", str(target), profile.commit, cwd=clone)
    try:
        yield target
    finally:
        git("worktree", "remove", "--force", str(target), cwd=clone, check=False)
        shutil.rmtree(tmp, ignore_errors=True)
        git("worktree", "prune", cwd=clone, check=False)


def apply_edits(root: Path, edits: list[Edit]) -> None:
    """Apply search/replace edits; each `old` must occur exactly once.

    An empty `old` creates a new file whose content is `new`.
    """
    for edit in edits:
        if edit.path.startswith("/") or ".." in Path(edit.path).parts:
            raise EditError(f"{edit.path}: path must be relative to the repository root")
        file = root / edit.path
        if edit.old == "":
            if file.exists():
                raise EditError(f"{edit.path}: empty 'old' is only allowed for new files")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(edit.new, encoding="utf-8", newline="\n")
            continue
        if not file.exists():
            raise EditError(f"{edit.path}: file does not exist")
        text = file.read_text(encoding="utf-8")
        count = text.count(edit.old)
        if count != 1:
            raise EditError(
                f"{edit.path}: 'old' text must occur exactly once, found {count}: "
                f"{edit.old[:120]!r}" + _nearest_text(text, edit.old)
            )
        file.write_text(text.replace(edit.old, edit.new, 1), encoding="utf-8", newline="\n")


def _nearest_text(text: str, old: str) -> str:
    """Show the closest real lines, so a repair attempt can copy the exact anchor."""
    import difflib

    lines = text.splitlines()
    first = next((l for l in old.splitlines() if l.strip()), "")
    match = difflib.get_close_matches(first, lines, n=1, cutoff=0.6)
    if not match:
        return ""
    i = lines.index(match[0])
    window = "\n".join(lines[i:i + max(len(old.splitlines()), 3) + 2])
    return f"\nThe closest text in the file is (copy it exactly):\n{window}"


def diff(root: Path) -> str:
    git("add", "-A", cwd=root)
    return git("diff", "--cached", "--no-color", cwd=root)


def patch_from_edits(profile: RepoProfile, edits: list[Edit]) -> str:
    with worktree(profile) as root:
        apply_edits(root, edits)
        return diff(root)


def read_files(profile: RepoProfile, paths: list[str]) -> dict[str, str]:
    clone = ensure_clone(profile)
    out = {}
    for p in paths:
        try:
            out[p] = git("show", f"{profile.commit}:{p}", cwd=clone)
        except RuntimeError:
            pass
    return out
