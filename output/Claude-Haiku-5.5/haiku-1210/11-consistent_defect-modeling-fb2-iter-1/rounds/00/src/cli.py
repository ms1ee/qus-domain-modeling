"""Command-line interface for the data processing and testing platform.

Usage examples:
    python -m src                       # same as "all"
    python -m src all --employee-id E001 --name "Alice"
    python -m src test
    python -m src score --format json --output reports/score.json
    python -m src demo
    python -m src functions
"""

import argparse
import sys
from typing import List, Optional

from . import utils
from .scoring import (
    DEFAULT_TESTS_DIR,
    OUTPUT_FORMATS,
    UnitTestResult,
    UserIdentity,
    render_report,
    run_scoring,
    run_unit_tests,
)

FUNCTION_LIST = """Available functions (module: src/utils.py)
  compare_numbers(a, b)                         -> -1 / 0 / 1
  filter_data(data, condition)                  -> list
  create_adder(n)                               -> callable(x) returning x + n
  extract_unique(data)                          -> list of elements occurring once
  recursive_replace(data, target, replacement)  -> same kind as data
  batch_map_replace(data, mapping)              -> same kind as data"""


def run_demo() -> str:
    """Execute every processing function on sample data and return a printable summary."""
    lines = ["Demo of data processing functions", "-" * 40]
    lines.append(f"compare_numbers(3, 7) = {utils.compare_numbers(3, 7)}")
    lines.append(f"compare_numbers(5, 5) = {utils.compare_numbers(5, 5)}")
    lines.append(
        "filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0) = "
        f"{utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0)}"
    )
    add10 = utils.create_adder(10)
    lines.append(f"create_adder(10)(5) = {add10(5)}")
    lines.append(
        "extract_unique(['a', 'b', 'a', 'c', 'b', 'd']) = "
        f"{utils.extract_unique(['a', 'b', 'a', 'c', 'b', 'd'])}"
    )
    template = {"env": "dev", "hosts": ["dev", "dev-db"], "port": 8080}
    lines.append(
        "recursive_replace(template, 'dev', 'prod') = "
        f"{utils.recursive_replace(template, 'dev', 'prod')}"
    )
    lines.append(
        "batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'}) = "
        f"{utils.batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'})}"
    )
    return "\n".join(lines)


def _test_summary(results: List[UnitTestResult]) -> str:
    total = len(results)
    passed = sum(1 for r in results if r.passed)
    lines = [f"Unit tests: {passed}/{total} passed"]
    for r in results:
        if not r.passed:
            lines.append(f"  [FAIL] {r.name}")
    if total == 0:
        lines.append("  No unit tests found.")
    return "\n".join(lines)


def _common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", dest="employee_id", default=argparse.SUPPRESS,
                        help="Employee ID used to mark the submission")
    parser.add_argument("--name", dest="name", default=argparse.SUPPRESS,
                        help="Submitter name used to mark the submission")
    parser.add_argument("--format", dest="format", choices=OUTPUT_FORMATS,
                        default=argparse.SUPPRESS, help="Score report format (default: text)")
    parser.add_argument("--output", dest="output", default=argparse.SUPPRESS,
                        help="Write the score report to this file")
    parser.add_argument("--tests-dir", dest="tests_dir", default=argparse.SUPPRESS,
                        help="Directory containing unit tests")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    _common_options(parser)
    parser.set_defaults(employee_id=None, name=None, format="text",
                        output=None, tests_dir=DEFAULT_TESTS_DIR)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.add_parser("all", help="Run demo, unit tests and scoring (default)")
    sub.add_parser("test", help="Run unit tests only")
    sub.add_parser("score", help="Run unit tests and produce a score report")
    sub.add_parser("demo", help="Run the data processing functions on sample data")
    sub.add_parser("functions", help="List available functions")

    for name in ("all", "test", "score", "demo", "functions"):
        _common_options(sub.choices[name])
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "functions":
        print(FUNCTION_LIST)
        return 0

    if command == "demo":
        print(run_demo())
        return 0

    if command == "test":
        results = run_unit_tests(args.tests_dir)
        print(_test_summary(results))
        return 0 if results and all(r.passed for r in results) else 1

    identity = UserIdentity(employee_id=args.employee_id or "anonymous",
                            name=args.name or "anonymous")

    if command == "all":
        print(run_demo())
        print()

    try:
        report = run_scoring(
            tests_dir=args.tests_dir,
            identity=identity,
            output_format=args.format,
            output_path=args.output,
        )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(render_report(report, args.format))
    if args.output:
        print(f"\nReport written to {args.output}")

    if command == "all":
        return 0 if report.all_passed else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
