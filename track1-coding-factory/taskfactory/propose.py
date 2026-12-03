"""Stage 1: propose realistic, novel, varied feature tasks."""

from __future__ import annotations

import json
import re

from taskfactory import config
from taskfactory.analyze import load_inventory, symbol_exists
from taskfactory.config import CACHE_DIR, RepoProfile
from taskfactory.llm import Conversation
from taskfactory.repo import ensure_clone, git

PROPOSALS_FILE = CACHE_DIR / "proposals.json"

CATEGORIES = [
    "parameter-type", "option-behaviour", "argument-behaviour", "help-formatting",
    "command-groups", "context-and-invocation", "testing-utilities", "shell-completion",
    "terminal-ui", "error-reporting", "decorators", "environment-and-config",
]

SYSTEM = f"""You design feature-development tasks for evaluating AI coding agents.
You are given an inventory of a real Python repository at a fixed commit.
Propose NEW features that a maintainer could plausibly accept.

Hard rules:
- New functionality or an extension of existing behaviour. Never a bug fix,
  refactor, rename, typing-only, docs-only or performance-only change.
- The feature must not already exist in the repository (check the inventory
  and the recent changes list).
- Implementable in roughly 40-250 lines of library code, using only the
  standard library and the repository itself, without network access.
- Behaviour must be precisely specifiable and testable with pytest and the
  repository's CliRunner, with deterministic results.
- No security exploits, no credentials, no external services.
- Proposals must differ substantively from each other and from the existing
  tasks: different modules, different behaviour, different category.
- category is one of: {", ".join(CATEGORIES)}.
- files_to_change lists existing repository paths (source files only).
- new_public_symbols lists every new public name the feature adds."""

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "proposals": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "id": {"type": "STRING", "description": "click-<short-kebab-name>"},
                    "title": {"type": "STRING"},
                    "category": {"type": "STRING", "enum": CATEGORIES},
                    "summary": {"type": "STRING"},
                    "user_story": {"type": "STRING"},
                    "behaviour": {"type": "STRING", "description": "precise behaviour, edge cases and errors"},
                    "files_to_change": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "new_public_symbols": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "difficulty": {"type": "STRING", "enum": ["easy", "medium", "hard"]},
                },
                "required": ["id", "title", "category", "summary", "user_story", "behaviour",
                             "files_to_change", "new_public_symbols", "difficulty"],
            },
        }
    },
    "required": ["proposals"],
}

BUGFIX_WORDS = re.compile(r"\b(fix|bug|regression|crash|typo|refactor|rename)\b", re.I)


def load_proposals() -> list[dict]:
    if PROPOSALS_FILE.exists():
        return json.loads(PROPOSALS_FILE.read_text(encoding="utf-8"))
    return []


def save_proposals(items: list[dict]) -> None:
    PROPOSALS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROPOSALS_FILE.write_text(json.dumps(items, indent=1), encoding="utf-8")


def existing_tasks() -> list[dict]:
    from taskfactory import spec as specmod

    out = []
    if config.SPECS_DIR.exists():
        for d in sorted(config.SPECS_DIR.iterdir()):
            if (d / "spec.toml").exists():
                s = specmod.load(d)
                out.append({"id": s.id, "title": s.title, "category": s.category,
                            "files": s.touched_source_files})
    return out


def screen(p: dict, profile: RepoProfile, taken_ids: set[str], files: set[str]) -> str | None:
    """Return a rejection reason, or None if the proposal is acceptable."""
    if not re.fullmatch(r"click-[a-z0-9]+(-[a-z0-9]+)*", p["id"]):
        return "bad id"
    if p["id"] in taken_ids:
        return "duplicate id"
    if BUGFIX_WORDS.search(p["title"] + " " + p["summary"]):
        return "looks like a bug fix or refactor"
    missing = [f for f in p["files_to_change"] if f not in files]
    if missing or not p["files_to_change"]:
        return f"unknown files {missing}"
    existing = [s for s in p["new_public_symbols"] if len(s) > 3 and symbol_exists(profile, s)]
    if existing:
        return f"symbols already exist: {existing}"
    return None


def propose(profile: RepoProfile, n: int) -> list[dict]:
    inv = load_inventory(profile)
    tasks = existing_tasks()
    previous = load_proposals()
    clone = ensure_clone(profile)
    files = set(git("ls-tree", "-r", "--name-only", profile.commit, cwd=clone).split())

    used_categories = [t["category"] for t in tasks]
    prompt = (
        f"Repository inventory:\n{json.dumps(inv)}\n\n"
        f"Existing tasks (do not repeat or overlap):\n{json.dumps(tasks)}\n\n"
        f"Earlier proposals (avoid repeats):\n"
        f"{json.dumps([{'id': p['id'], 'title': p['title']} for p in previous])}\n\n"
        f"Categories already used: {used_categories}. Prefer unused categories.\n"
        f"Propose {n + 3} features."
    )
    convo = Conversation(SYSTEM, SCHEMA, purpose="propose", temperature=0.9)
    raw = convo.ask(prompt)["proposals"]

    taken = {p["id"] for p in previous} | {t["id"] for t in tasks}
    accepted, categories = [], set(used_categories)
    for p in raw:
        reason = screen(p, profile, taken, files)
        if reason is None and p["category"] in categories:
            reason = "category already covered"
        if reason:
            print(f"  rejected {p['id']}: {reason}")
            continue
        p["status"] = "new"
        accepted.append(p)
        taken.add(p["id"])
        categories.add(p["category"])
        if len(accepted) >= n:
            break
    save_proposals(previous + accepted)
    print(f"  tokens: {convo.usage}")
    return accepted
