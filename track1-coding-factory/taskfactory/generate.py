"""End-to-end: propose and author until N validated, varied tasks exist."""

from __future__ import annotations

from taskfactory import config
from taskfactory import spec as specmod
from taskfactory.author import author
from taskfactory.config import RepoProfile
from taskfactory.diversity import check
from taskfactory.propose import load_proposals, propose
from taskfactory.summary import write_summary

MAX_PROPOSAL_ROUNDS = 4


def _spec_count() -> int:
    if not config.SPECS_DIR.exists():
        return 0
    return sum(1 for d in config.SPECS_DIR.iterdir() if (d / "spec.toml").exists())


def generate(profile: RepoProfile, n: int, attempts: int) -> bool:
    rounds = 0
    while _spec_count() < n:
        pending = [p for p in load_proposals() if p.get("status") == "new"]
        if not pending:
            if rounds >= MAX_PROPOSAL_ROUNDS:
                print("stopping: proposal budget exhausted")
                break
            rounds += 1
            print(f"proposing (round {rounds})")
            pending = propose(profile, max(2, n - _spec_count()))
            if not pending:
                continue
        proposal = pending[0]
        print(f"authoring {proposal['id']}: {proposal['title']}")
        author(profile, proposal["id"], max_attempts=attempts)

    specs = [specmod.load(d) for d in sorted(config.SPECS_DIR.iterdir()) if (d / "spec.toml").exists()]
    result = check(specs)
    print(f"diversity: {'PASS' if result['passed'] else 'FAIL'}")
    for p in result["problems"]:
        print(f"  - {p}")
    print(f"summary: {write_summary()}")
    return _spec_count() >= n and result["passed"]
