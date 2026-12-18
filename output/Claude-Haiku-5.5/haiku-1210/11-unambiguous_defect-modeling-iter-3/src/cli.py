"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/cli.py info
    python src/cli.py demo
    python src/cli.py test
    python src/cli.py score --employee-id E001 --name "Alice"
    python src/cli.py run --employee-id E001 --name "Alice"
"""

import argparse
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from dataplatform.registry import build_platform  # noqa: E402
from scoring.score import (  # noqa: E402
    ScoringScript,
    archive_report,
    build_suite,
    format_report,
    make_identity,
)
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo() -> None:
    """Print example outputs of every processing function."""
    print("compare_numbers(3, 5)        ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", compare_numbers(7, 5))
    print("filter_data([1..10], even)   ->", filter_data(range(1, 11), lambda x: x % 2 == 0))
    add_ten = create_adder(10)
    print("create_adder(10)(5)          ->", add_ten(5))
    print("extract_unique([3,1,3,2,1])  ->", extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "{{ENV}}", "paths": ["{{ENV}}/a", {"deep": "{{ENV}}"}]}
    print("recursive_replace(config)    ->", recursive_replace(config, "{{ENV}}", "prod"))
    codes = {"A": "Alpha", "B": "Beta"}
    print("batch_map_replace(list)      ->", batch_map_replace(["A", "B", "C"], codes))
    print("batch_map_replace(dict)      ->", batch_map_replace({"x": "A", "y": "B"}, codes))


def run_tests() -> bool:
    """Run all unit tests and return True if they all passed."""
    suite = build_suite()
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def cmd_info(args, identity) -> int:
    print(build_platform().describe())
    return 0


def cmd_demo(args, identity) -> int:
    run_demo()
    return 0


def cmd_test(args, identity) -> int:
    return 0 if run_tests() else 1


def cmd_score(args, identity) -> int:
    report = ScoringScript().run(identity)
    print(format_report(report))
    if not args.no_archive:
        print(f"Archived to: {archive_report(report)}")
    return 0


def cmd_run(args, identity) -> int:
    print("== Platform ==")
    print(build_platform().describe())
    print("== Demo ==")
    run_demo()
    print("\n== Unit tests ==")
    tests_ok = run_tests()
    print("\n== Scoring ==")
    report = ScoringScript().run(identity)
    print(format_report(report))
    if not args.no_archive:
        print(f"Archived to: {archive_report(report)}")
    return 0 if tests_ok else 1


def _add_identity_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", help="Employee ID of the submitter")
    parser.add_argument("--name", help="Name of the submitter")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Local data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info", help="Show platform modules and functions").set_defaults(func=cmd_info)
    sub.add_parser("demo", help="Run example outputs of processing functions").set_defaults(func=cmd_demo)
    sub.add_parser("test", help="Run all unit tests").set_defaults(func=cmd_test)

    for name, func, help_text in (
        ("score", cmd_score, "Run tests and compute the local score"),
        ("run", cmd_run, "Run demo, tests and scoring in one command"),
    ):
        p = sub.add_parser(name, help=help_text)
        _add_identity_args(p)
        p.add_argument("--no-archive", action="store_true", help="Do not archive the report")
        p.set_defaults(func=func)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = {}
    if args.command in ("score", "run"):
        try:
            identity = make_identity(args.employee_id, args.name)
        except ValueError as exc:
            parser.error(str(exc))

    return args.func(args, identity)


if __name__ == "__main__":
    sys.exit(main())
