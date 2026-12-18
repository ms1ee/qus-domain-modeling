"""Command-line interface for the platform.

Usage (from the project root):
    python -m src                       # run demo, tests and scoring
    python -m src run                   # demo of all data processing functions
    python -m src test                  # run unit tests only
    python -m src score --employee-id E001 --name "Alice"
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, TextIO

from .utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
from .scoring import (
    DEFAULT_REPORT_DIR,
    compute_report,
    format_text,
    run_tests,
    save_report,
)

COMMANDS = ("all", "run", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=COMMANDS,
        help="all: demo + tests + score (default); run: demo only; "
             "test: unit tests only; score: tests and score report",
    )
    parser.add_argument("--employee-id", default=None, help="Submitter employee ID")
    parser.add_argument("--name", default=None, help="Submitter name")
    parser.add_argument(
        "--report-dir",
        default=str(DEFAULT_REPORT_DIR),
        help="Directory where the JSON score report is saved",
    )
    parser.add_argument("--json", action="store_true", help="Print the score report as JSON")
    return parser


def run_demo(out: TextIO) -> None:
    """Print a demonstration of every data processing function."""
    out.write("== Numeric comparator ==\n")
    out.write("compare_numbers(1, 2) = {}\n".format(compare_numbers(1, 2)))
    out.write("compare_numbers(5, 5) = {}\n".format(compare_numbers(5, 5)))
    out.write("compare_numbers(3.5, 2) = {}\n".format(compare_numbers(3.5, 2)))

    out.write("\n== Conditional filter ==\n")
    out.write("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) = {}\n".format(
        filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)))

    out.write("\n== Dynamic adder generator ==\n")
    add10 = create_adder(10)
    out.write("create_adder(10)(5) = {}\n".format(add10(5)))

    out.write("\n== Unique list extractor ==\n")
    out.write("extract_unique(['a', 'b', 'a', 'c', 'b']) = {}\n".format(
        extract_unique(["a", "b", "a", "c", "b"])))

    out.write("\n== Recursive replacer ==\n")
    config = {"host": "{{env}}", "nested": ["{{env}}", {"k": "{{env}}"}]}
    out.write("recursive_replace(config, '{{env}}', 'prod') = {}\n".format(
        json.dumps(recursive_replace(config, "{{env}}", "prod"))))

    out.write("\n== Batch mapper & replacer ==\n")
    mapping = {
        "labels": {"A": "Alpha"},
        "ids": {1: "one", 2: "two"},
    }
    out.write("batch_map_replace(['A', 1, 2, 'Z'], mapping) = {}\n".format(
        batch_map_replace(["A", 1, 2, "Z"], mapping)))


def print_test_summary(outcomes: List, out: TextIO) -> None:
    failed = [o for o in outcomes if not o.passed]
    for o in failed:
        out.write("FAILED: {} {}\n".format(o.test_id, ("- " + o.message) if o.message else ""))
    out.write("Tests passed: {}/{}\n".format(len(outcomes) - len(failed), len(outcomes)))
    if not outcomes:
        out.write("No tests found in the tests/ directory.\n")


def _score(args: argparse.Namespace, out: TextIO) -> List:
    submitter = None
    if args.employee_id or args.name:
        submitter = {"employeeId": args.employee_id, "name": args.name}
    outcomes = run_tests()
    report = compute_report(outcomes, submitter)
    path = save_report(report, Path(args.report_dir))
    if args.json:
        out.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    else:
        out.write(format_text(report) + "\n")
    out.write("Report saved to: {}\n".format(path))
    return outcomes


def main(argv: Optional[List[str]] = None, out: Optional[TextIO] = None) -> int:
    """Entry point. Returns process exit code (0 = success, 1 = some test failed)."""
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.employee_id is not None and not args.employee_id.strip():
        parser.error("--employee-id must not be empty")
    if args.name is not None and not args.name.strip():
        parser.error("--name must not be empty")

    if args.command == "run":
        run_demo(out)
        return 0

    if args.command == "test":
        outcomes = run_tests()
        print_test_summary(outcomes, out)
        return 0 if all(o.passed for o in outcomes) else 1

    if args.command == "score":
        outcomes = _score(args, out)
        return 0 if all(o.passed for o in outcomes) else 1

    # command == "all"
    run_demo(out)
    out.write("\n")
    outcomes = _score(args, out)
    print_test_summary(outcomes, out)
    return 0 if all(o.passed for o in outcomes) else 1
