"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src.cli demo
    python -m src.cli test
    python -m src.cli score --employee-id E001 --name "Alice" --output report.json
    python -m src.cli run --employee-id E001 --name "Alice"
"""

import argparse
import io
import sys
import unittest
from typing import List, Optional

from src import scoring
from src.scoring import DEFAULT_TESTS_DIR, UserIdentity
from src import utils


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Data processing and automated testing platform (CLI).",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("demo", help="Run example calls of all processing functions.")

    p_test = sub.add_parser("test", help="Run all unit tests in tests/.")
    p_test.add_argument("--tests-dir", default=str(DEFAULT_TESTS_DIR))

    p_score = sub.add_parser("score", help="Run tests and produce a local score report.")
    _add_score_args(p_score)

    p_run = sub.add_parser("run", help="Run demo, tests and scoring in one command.")
    _add_score_args(p_run)

    return parser


def _add_score_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--tests-dir", default=str(DEFAULT_TESTS_DIR))
    p.add_argument("--employee-id", default=None, help="Employee ID for result archiving.")
    p.add_argument("--name", default=None, help="Participant name for result archiving.")
    p.add_argument("--output", default=None, help="Optional path to write the JSON report.")
    p.add_argument("--json", action="store_true", help="Print the report as JSON to stdout.")


def _identity_from_args(args, parser: argparse.ArgumentParser) -> Optional[UserIdentity]:
    if args.employee_id is None and args.name is None:
        return None
    if not args.employee_id or not args.name:
        parser.error("--employee-id and --name must be provided together")
    return UserIdentity(employee_id=args.employee_id, name=args.name)


def _run_demo() -> None:
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(3.5, 1) =", utils.compare_numbers(3.5, 1))

    print("== Conditional Filter ==")
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("== Unique List Extractor ==")
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("== Recursive Replacer ==")
    data = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(data, 1, 0) =", utils.recursive_replace(data, 1, 0))

    print("== Batch Mapper & Replacer ==")
    print(
        "batch_map_replace(['red','blue'], {'red':'R','blue':'B'}) =",
        utils.batch_map_replace(["red", "blue"], {"red": "R", "blue": "B"}),
    )


def _run_tests(tests_dir: str) -> int:
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def _run_score(args, parser: argparse.ArgumentParser) -> int:
    identity = _identity_from_args(args, parser)
    report = scoring.run_scoring(tests_dir=args.tests_dir, identity=identity)
    if args.json:
        import json

        print(json.dumps(scoring.report_to_dict(report), indent=2, ensure_ascii=False))
    else:
        print(scoring.format_report(report))
    if args.output:
        path = scoring.write_report(report, args.output)
        print(f"Report written to {path}")
    all_passed = report.overall_pass_rate == 1.0 and bool(report.test_cases)
    return 0 if all_passed else 1


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "demo":
        _run_demo()
        return 0
    if args.command == "test":
        return _run_tests(args.tests_dir)
    if args.command == "score":
        return _run_score(args, parser)
    if args.command == "run":
        _run_demo()
        print()
        return _run_score(args, parser)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
