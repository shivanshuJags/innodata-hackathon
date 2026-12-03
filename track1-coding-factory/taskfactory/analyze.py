"""Repository inventory: a compact map of the public API used as LLM context."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from taskfactory.config import CACHE_DIR, RepoProfile
from taskfactory.repo import ensure_clone, git


def _doc_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node) or ""
    return doc.strip().split("\n")[0][:120]


def inventory(profile: RepoProfile) -> dict:
    clone = ensure_clone(profile)
    files = git("ls-tree", "-r", "--name-only", profile.commit, cwd=clone).split()
    modules = {}
    for path in files:
        if not (path.startswith(profile.source_dir) and path.endswith(".py")):
            continue
        source = git("show", f"{profile.commit}:{path}", cwd=clone)
        tree = ast.parse(source)
        entries = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                methods = [
                    n.name for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and (not n.name.startswith("_") or n.name == "__init__")
                ]
                entries.append({"class": node.name, "doc": _doc_line(node), "methods": methods})
            elif isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                entries.append({"function": node.name, "doc": _doc_line(node)})
        modules[path] = {"lines": source.count("\n"), "public": entries}

    tests = {
        p: git("show", f"{profile.commit}:{p}", cwd=clone).count("\ndef test_")
        for p in files if p.startswith(f"{profile.test_dir}/") and p.endswith(".py")
    }
    changes = git("show", f"{profile.commit}:CHANGES.md", cwd=clone)
    recent = re.findall(r"^- (.+)$", changes.split("## Version 8.3.0")[0], re.MULTILINE)
    return {
        "repository": profile.url,
        "base_commit": profile.commit,
        "base_tag": profile.tag,
        "modules": modules,
        "test_files": tests,
        "recent_changes": [c[:160] for c in recent[:60]],
    }


def write_inventory(profile: RepoProfile) -> Path:
    path = CACHE_DIR / f"inventory-{profile.name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(inventory(profile), indent=1), encoding="utf-8")
    return path


def load_inventory(profile: RepoProfile) -> dict:
    path = CACHE_DIR / f"inventory-{profile.name}.json"
    if not path.exists():
        write_inventory(profile)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("base_commit") != profile.commit:
        write_inventory(profile)
        data = json.loads(path.read_text(encoding="utf-8"))
    return data


def symbol_exists(profile: RepoProfile, name: str) -> bool:
    """True if a class, function or attribute with this name exists at base."""
    clone = ensure_clone(profile)
    pattern = rf"(class|def)\s+{re.escape(name)}\b|\b{re.escape(name)}\s*="
    out = git("grep", "-E", "-l", pattern, profile.commit, "--", profile.source_dir,
              cwd=clone, check=False)
    return bool(out.strip())
