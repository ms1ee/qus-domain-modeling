#!/usr/bin/env python3
"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py                       # demo + score (default "all")
    python src/main.py demo
    python src/main.py test
    python src/main.py score --name "Alice" --id E1001
"""

import argparse
import os
import re
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scorer import format_report, run_scoring  # noqa: E402


def _sanitize(text):
    """Make a string safe for use inside a file name."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def run_demo():
    """Print example results of every utility function."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(1, 2)        ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2)        ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2)        ->", utils.compare_numbers(3, 2))
    print("filter_data([1,2,3,4], even) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)          ->", add5(10))
    print("extract_unique([a,b,a,c,b])  ->",
          utils.extract_unique(["a", "b", "a", "c", "b"]))
    print("recursive_replace(nested)    ->",
          utils.recursive_replace({"k": [1, {"v": 1}], "z": 2}, 1, "one"))
    print("batch_map_replace(list)      ->",
          utils.batch_map_replace(["cat", "dog", "bird"],
                                  {"cat": "feline", "dog": "canine"}))
    print()


def run_tests():
    """Run all unit tests with verbose output. Returns True on success."""
    if not os.path.isdir(TESTS_DIR):
        print(f"No tests directory found at {TESTS_DIR}")
        return False
    suite = unittest.defaultTestLoader.discover(TESTS_DIR, top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(name=None, identity=None):
    """Compute scores, print the report and archive it under reports/."""
    report = run_scoring(TESTS_DIR)
    text = format_report(report, name=name, identity=identity)
    print(text)

    os.makedirs(REPORTS_DIR, exist_ok=True)
    stamp = report.generated_at.replace(":", "").replace(" ", "_").replace("-", "")
    parts = ["report"]
    if identity:
        parts.append(_sanitize(identity))
    if name:
        parts.append(_sanitize(name))
    parts.append(stamp)
    path = os.path.join(REPORTS_DIR, "_".join(parts) + ".txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    print(f"Report saved to: {path}")
    return report


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["all", "demo", "test", "score"],
        help="all: demo + tests + score (default); demo; test; score",
    )
    parser.add_argument("--name", help="Participant name for the report")
    parser.add_argument("--id", dest="identity", help="Participant ID (e.g. employee ID)")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ok = True

    if args.command in ("all", "demo"):
        run_demo()
    if args.command in ("all", "test"):
        ok = run_tests() and ok
    if args.command in ("all", "score"):
        run_score(name=args.name, identity=args.identity)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
