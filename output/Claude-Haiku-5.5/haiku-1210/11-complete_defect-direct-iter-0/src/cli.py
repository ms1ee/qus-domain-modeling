"""Command-line entry point.

Examples:
    python src/cli.py                       # demo + tests + score
    python src/cli.py test                  # run unit tests only
    python src/cli.py score --employee-id E001 --name "Alice"
    python src/cli.py demo
"""

import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import scoring  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo() -> None:
    """Print examples of every data processing function."""
    print("== Demo: Data Processing Module ==")
    print("compare_numbers(3, 5)          ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", compare_numbers(5, 5))
    print("compare_numbers(7, 2)          ->", compare_numbers(7, 2))
    print("filter_data([1,2,3,4], even)   ->",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)            ->", add10(5))
    print("extract_unique([3,1,3,2,1])    ->", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'x', 'y') ->",
          recursive_replace({"a": ["x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map) ->",
          batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description="Data processing platform: demo, tests and local scoring.",
    )
    parser.add_argument(
        "command", nargs="?", default="all",
        choices=["all", "demo", "test", "score"],
        help="all: demo + tests + score (default); demo; test; score",
    )
    parser.add_argument("--employee-id", default="anonymous",
                        help="Employee ID used to mark and archive the result")
    parser.add_argument("--name", default="anonymous",
                        help="Name used to mark and archive the result")
    parser.add_argument("--report-dir", default=scoring.REPORT_DIR,
                        help="Directory where score reports are archived")
    parser.add_argument("--tests-dir", default=scoring.TESTS_DIR,
                        help="Directory containing the unit tests")
    parser.add_argument("--verbosity", type=int, default=1,
                        help="Test runner verbosity (default: 1)")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in ("all", "demo"):
        run_demo()
        print()

    if args.command == "demo":
        return 0

    print(f"Submitter: {args.employee_id} / {args.name}")
    result, report = scoring.evaluate(verbosity=args.verbosity,
                                      tests_dir=args.tests_dir)

    if args.command in ("all", "score"):
        print()
        print(scoring.format_report(report, args.employee_id, args.name))
        path = scoring.archive_report(report, args.employee_id, args.name,
                                      report_dir=args.report_dir)
        print(f"Report archived to: {path}")

    all_passed = result.wasSuccessful()
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
