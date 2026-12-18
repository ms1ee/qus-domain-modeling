"""Command-line interface for the data processing platform.

Usage examples::

    python -m src demo
    python -m src test --employee-id E001 --name "Alice"
    python -m src score --format json --output reports/score.json
    python -m src all --employee-id E001 --name "Alice"
"""

import argparse
import sys
from typing import List, Optional

from . import PLATFORM_NAME, __version__
from . import scoring
from . import utils


def _add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Submitter employee ID (for archiving)")
    parser.add_argument("--name", dest="name", default=None,
                        help="Submitter name (for archiving)")


def _add_score_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", dest="fmt", choices=["text", "json"], default="text",
                        help="Report output format (default: text)")
    parser.add_argument("--output", dest="output", default=None,
                        help="Optional file path to archive the report")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{__version__}: data processing and automated testing.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    demo_p = subparsers.add_parser("demo", help="Run demonstration of all functions")
    _add_common_arguments(demo_p)

    test_p = subparsers.add_parser("test", help="Run all automated unit tests")
    _add_common_arguments(test_p)

    score_p = subparsers.add_parser("score", help="Run tests and produce a score report")
    _add_common_arguments(score_p)
    _add_score_arguments(score_p)

    all_p = subparsers.add_parser("all", help="Run demo, tests and score report")
    _add_common_arguments(all_p)
    _add_score_arguments(all_p)

    return parser


def _print_identity(args: argparse.Namespace) -> None:
    if args.name or args.employee_id:
        print(f"Submitted by: {args.name or 'N/A'} (ID: {args.employee_id or 'N/A'})")


def cmd_demo(args: argparse.Namespace) -> int:
    _print_identity(args)
    print("=== Demo ===")
    print("compare_numbers(1, 2)                 ->", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5)                 ->", utils.compare_numbers(5, 5))
    print("compare_numbers(9, 3)                 ->", utils.compare_numbers(9, 3))
    print("filter_data([1..10], even)            ->",
          utils.filter_data(list(range(1, 11)), lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)                   ->", add5(10))
    print("extract_unique([3,1,3,2,1])           ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'old', 'new'):")
    nested = {"a": ["old", {"b": "old"}], "c": "keep"}
    print("   ->", utils.recursive_replace(nested, "old", "new"))
    print("batch_map_replace(['cat','dog'], map):")
    print("   ->", utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    _print_identity(args)
    result = scoring.run_tests_verbose()
    return 0 if result.wasSuccessful() else 1


def _score(args: argparse.Namespace) -> scoring.ScoreReport:
    outcomes = scoring.collect_outcomes()
    return scoring.build_report(outcomes, employee_id=args.employee_id,
                                name=args.name, fmt=args.fmt)


def cmd_score(args: argparse.Namespace) -> int:
    report = _score(args)
    print(scoring.format_report(report))
    if args.output:
        scoring.write_report(report, args.output)
        print(f"Report archived to: {args.output}")
    return 0


def cmd_all(args: argparse.Namespace) -> int:
    cmd_demo(args)
    print()
    outcomes = scoring.collect_outcomes()
    report = scoring.build_report(outcomes, employee_id=args.employee_id,
                                  name=args.name, fmt=args.fmt)
    print(scoring.format_report(report))
    if args.output:
        scoring.write_report(report, args.output)
        print(f"Report archived to: {args.output}")
    failed = any(o.status == scoring.FAILED for o in outcomes)
    return 1 if failed else 0


_COMMANDS = {
    "demo": cmd_demo,
    "test": cmd_test,
    "score": cmd_score,
    "all": cmd_all,
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    return _COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
