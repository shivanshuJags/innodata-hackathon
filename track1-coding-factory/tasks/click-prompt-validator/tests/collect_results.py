"""Pytest plugin that records the outcome of every test by node id.

Loaded with ``-p collect_results``; writes JSON to ``$HARBOR_RESULTS_PATH``.
Outcomes: passed, failed, error, skipped, xfailed, xpassed.
"""

from __future__ import annotations

import json
import os

_results: dict[str, str] = {}


def pytest_runtest_logreport(report):
    if report.when == "call":
        if hasattr(report, "wasxfail"):
            _results[report.nodeid] = "xfailed" if report.skipped else "xpassed"
        else:
            _results[report.nodeid] = report.outcome
    elif report.failed:
        # A setup or teardown failure overrides a passing call.
        _results[report.nodeid] = "error"
    elif report.skipped and report.nodeid not in _results:
        _results[report.nodeid] = "skipped"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("HARBOR_RESULTS_PATH")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_results, f, indent=1, sort_keys=True)
