"""Command-line entry point.

    safetrace build NAME [-n PER_DIFFICULTY]   generate, render and validate a dataset
    safetrace render SEED DIFFICULTY OUT.png    render one plant (add --scan for the scanned look)
    safetrace export NAME                       export Harbor tasks from a dataset
    safetrace harbor-validate                   run nop and oracle on every exported task
    safetrace eval NAME RUN [-n PER_CELL]       evaluate Gemini (image, scan, text conditions)
    safetrace explorer NAME [--run RUN]         write explorer/data.js; open explorer/index.html
"""

from __future__ import annotations

import argparse
import json
import sys


def main() -> None:
    parser = argparse.ArgumentParser(prog="safetrace", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build"); p.add_argument("name"); p.add_argument("-n", type=int, default=50)
    p.add_argument("--start-seed", type=int, default=0)
    p = sub.add_parser("render"); p.add_argument("seed", type=int); p.add_argument("difficulty")
    p.add_argument("out"); p.add_argument("--scan", action="store_true")
    p = sub.add_parser("export"); p.add_argument("name")
    sub.add_parser("harbor-validate")
    p = sub.add_parser("eval"); p.add_argument("name"); p.add_argument("run")
    p.add_argument("-n", type=int, default=2, help="questions per (difficulty, level) cell")
    p.add_argument("--conditions", default="image,scan,text")
    p = sub.add_parser("explorer"); p.add_argument("name"); p.add_argument("--run")
    args = parser.parse_args()

    if args.command == "build":
        from safetrace.dataset import build
        report = build(args.name, args.n, args.start_seed)
        print(json.dumps({k: v for k, v in report.items() if k != "rejections"}, indent=1))
    elif args.command == "render":
        from safetrace.generate import generate
        from safetrace.render import render, scan
        img, _ = render(generate(args.seed, args.difficulty))
        (scan(img, args.seed)[0] if args.scan else img).save(args.out)
        print(f"wrote {args.out}")
    elif args.command == "export":
        from safetrace.harbor import export
        tasks = export(args.name)
        print(f"exported {len(tasks)} Harbor tasks")
    elif args.command == "harbor-validate":
        from safetrace.dataset import ROOT
        from safetrace.harbor import validate_tasks
        report = validate_tasks(ROOT / "validation" / "harbor")
        print(f"{report['passed']}/{report['tasks']} tasks passed")
        sys.exit(0 if report["passed"] == report["tasks"] else 1)
    elif args.command == "eval":
        from safetrace.evaluate import run
        out = run(args.name, args.run, args.n, args.conditions.split(","))
        print((out / "SUMMARY.md").read_text(encoding="utf-8"))
    elif args.command == "explorer":
        from safetrace.explorer import write
        print(f"wrote {write(args.name, args.run)}; open explorer/index.html")


if __name__ == "__main__":
    main()
