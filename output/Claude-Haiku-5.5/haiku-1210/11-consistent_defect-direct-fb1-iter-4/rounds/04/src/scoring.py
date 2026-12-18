"""Local test runner and score reporter.

Runs all unit tests under tests/, computes per-module pass rates and an
overall total score, and prints a report. Optionally writes a JSON report.
"""

import json
import os
import sys
import time
import unittest
from collections import OrderedDict
from typing import Dict, List, Optional


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _OutcomeTracker(unittest.TestResult):
    """Records a pass/fail/skip outcome for every individual test."""

    def __init__(self):
        super().__init__()
        self.outcomes: Dict[str, str] = {}

    def startTest(self, test):
        super().startTest(test)
        # Default to failure; overwritten only on explicit success/skip.
        self.outcomes[test.id()] = "fail"

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes[test.id()] = "pass"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes[test.id()] = "skip"

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = "fail"

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes[test.id()] = "fail"

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.outcomes[test.id()] = "fail"


def _module_of(test_id: str) -> str:
    parts = test_id.split(".")
    if len(parts) >= 3:
        return ".".join(parts[:-2])
    return test_id


def _flatten(suite):
    if isinstance(suite, unittest.TestSuite):
        for item in suite:
            yield from _flatten(item)
    else:
        yield suite


def run_tests(project_root: str = PROJECT_ROOT, stream=None) -> Dict[str, str]:
    """Discover and run tests in <project_root>/tests; return id -> outcome."""
    tests_dir = os.path.join(project_root, "tests")
    if not os.path.isdir(tests_dir):
        return {}
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=project_root)
    tracker = _OutcomeTracker()
    # Ensure every discovered test id is registered even if it never starts.
    for test in _flatten(suite):
        tracker.outcomes.setdefault(test.id(), "fail")
    suite.run(tracker)
    return tracker.outcomes


def compute_scores(outcomes: Dict[str, str]) -> dict:
    """Compute per-module pass rates and total score (0-100)."""
    modules: "OrderedDict[str, dict]" = OrderedDict()
    for test_id, outcome in sorted(outcomes.items()):
        module = _module_of(test_id)
        entry = modules.setdefault(module, {"total": 0, "passed": 0, "failed": 0, "skipped": 0})
        entry["total"] += 1
        if outcome == "pass":
            entry["passed"] += 1
        elif outcome == "skip":
            entry["skipped"] += 1
        else:
            entry["failed"] += 1

    module_scores = {}
    for name, entry in modules.items():
        rate = (entry["passed"] / entry["total"] * 100.0) if entry["total"] else 0.0
        module_scores[name] = dict(entry, pass_rate=round(rate, 2))

    total = sum(e["total"] for e in modules.values())
    passed = sum(e["passed"] for e in modules.values())
    total_score = round(passed / total * 100.0, 2) if total else 0.0
    return {
        "modules": module_scores,
        "total_tests": total,
        "passed_tests": passed,
        "total_score": total_score,
    }


def format_report(scores: dict, user_id: Optional[str], user_name: Optional[str]) -> str:
    lines: List[str] = []
    lines.append("=" * 60)
    lines.append("Local Score Report")
    lines.append(f"Time      : {time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"User ID   : {user_id or 'N/A'}")
    lines.append(f"User Name : {user_name or 'N/A'}")
    lines.append("-" * 60)
    header = f"{'Module':<40}{'Passed':>8}{'Total':>7}{'Rate%':>9}"
    lines.append(header)
    for name, entry in scores["modules"].items():
        lines.append(f"{name:<40}{entry['passed']:>8}{entry['total']:>7}{entry['pass_rate']:>9.2f}")
    lines.append("-" * 60)
    lines.append(f"Tests passed : {scores['passed_tests']}/{scores['total_tests']}")
    lines.append(f"TOTAL SCORE  : {scores['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def score(user_id: Optional[str] = None, user_name: Optional[str] = None,
          output_json: Optional[str] = None, project_root: str = PROJECT_ROOT) -> dict:
    """Run tests, print the report, optionally save JSON, and return the scores."""
    outcomes = run_tests(project_root)
    scores = compute_scores(outcomes)
    scores["user_id"] = user_id
    scores["user_name"] = user_name
    print(format_report(scores, user_id, user_name))
    if output_json:
        directory = os.path.dirname(os.path.abspath(output_json))
        os.makedirs(directory, exist_ok=True)
        with open(output_json, "w", encoding="utf-8") as fh:
            json.dump(scores, fh, indent=2, ensure_ascii=False)
        print(f"Report saved to {output_json}")
    return scores


if __name__ == "__main__":
    result = score()
    sys.exit(0 if result["total_score"] == 100.0 else 1)
