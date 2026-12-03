"""Command-line entry point.

    taskfactory build <spec-id|all>       render Harbor packages from specs
    taskfactory validate <spec-id|all>    build + full validation matrix
    taskfactory analyze                   inventory the repository (LLM context)
    taskfactory propose -n N              ask the LLM for feature proposals
    taskfactory author <proposal-id>      ask the LLM to write a spec, with repair loop
    taskfactory generate -n N             propose + author + validate until N tasks pass
    taskfactory diversity                 check variation across specs
    taskfactory summary                   write validation/SUMMARY.md
    taskfactory llm-models                list Gemini models available to your key
"""

from __future__ import annotations

import argparse
import json
import sys

from taskfactory import config, package, spec as specmod


def _spec_ids(arg: str) -> list[str]:
    if arg != "all":
        return [arg]
    return sorted(p.name for p in config.SPECS_DIR.iterdir() if (p / "spec.toml").exists())


def cmd_build(args) -> int:
    for sid in _spec_ids(args.spec):
        spec = specmod.load(config.SPECS_DIR / sid)
        task = package.build(spec, config.DEFAULT_PROFILE, config.TASKS_DIR)
        print(f"built {task} (no test lists yet: run `taskfactory validate {sid}`)")
    return 0


def cmd_validate(args) -> int:
    from taskfactory.validate import validate

    failed = 0
    for sid in _spec_ids(args.spec):
        spec = specmod.load(config.SPECS_DIR / sid)
        task = package.build(spec, config.DEFAULT_PROFILE, config.TASKS_DIR)
        report = validate(spec, config.DEFAULT_PROFILE, task, harbor=not args.no_harbor)
        status = "PASS" if report["passed"] else "FAIL"
        print(f"[{status}] {sid}: f2p={report['lists']['fail_to_pass']} "
              f"p2p={report['lists']['pass_to_pass']}", end="")
        if "harbor" in report:
            h = report["harbor"]
            print(f" nop={h['nop']['reward']} oracle={h['oracle']['reward']}", end="")
        if "mutation" in report:
            print(f" mutants killed={report['mutation']['killed']}/{report['mutation']['total']}", end="")
        print()
        for p in report["problems"]:
            print(f"    - {p}")
        failed += not report["passed"]
    return 1 if failed else 0


def cmd_analyze(args) -> int:
    from taskfactory.analyze import write_inventory

    path = write_inventory(config.DEFAULT_PROFILE)
    print(f"wrote {path}")
    return 0


def cmd_propose(args) -> int:
    from taskfactory.propose import propose

    proposals = propose(config.DEFAULT_PROFILE, args.n)
    for p in proposals:
        print(f"{p['id']}: [{p['category']}] {p['title']}")
    return 0


def cmd_author(args) -> int:
    from taskfactory.author import author

    ok, sid = author(config.DEFAULT_PROFILE, args.proposal, max_attempts=args.attempts)
    print(f"{'authored' if ok else 'gave up on'} {sid}")
    return 0 if ok else 1


def cmd_generate(args) -> int:
    from taskfactory.generate import generate

    return 0 if generate(config.DEFAULT_PROFILE, args.n, args.attempts) else 1


def cmd_diversity(args) -> int:
    from taskfactory.diversity import check

    result = check([specmod.load(config.SPECS_DIR / s) for s in _spec_ids("all")])
    print(json.dumps(result, indent=1))
    return 0 if result["passed"] else 1


def cmd_summary(args) -> int:
    from taskfactory.summary import write_summary

    print(f"wrote {write_summary()}")
    return 0


def cmd_llm_models(args) -> int:
    from taskfactory.llm import list_models

    for name in list_models():
        print(name)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="taskfactory", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("build"); p.add_argument("spec"); p.set_defaults(func=cmd_build)
    p = sub.add_parser("validate"); p.add_argument("spec")
    p.add_argument("--no-harbor", action="store_true", help="skip the Harbor nop/oracle runs")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("analyze"); p.set_defaults(func=cmd_analyze)
    p = sub.add_parser("propose"); p.add_argument("-n", type=int, default=8)
    p.set_defaults(func=cmd_propose)
    p = sub.add_parser("author"); p.add_argument("proposal")
    p.add_argument("--attempts", type=int, default=4); p.set_defaults(func=cmd_author)
    p = sub.add_parser("generate"); p.add_argument("-n", type=int, default=5)
    p.add_argument("--attempts", type=int, default=4); p.set_defaults(func=cmd_generate)
    p = sub.add_parser("diversity"); p.set_defaults(func=cmd_diversity)
    p = sub.add_parser("summary"); p.set_defaults(func=cmd_summary)
    p = sub.add_parser("llm-models"); p.set_defaults(func=cmd_llm_models)

    args = parser.parse_args()
    from taskfactory.llm import LLMError

    try:
        sys.exit(args.func(args))
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)
