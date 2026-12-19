"""Command-line entry point for the local data processing platform.

Usage:
    python src/main.py demo
    python src/main.py test
    python src/main.py score  --employee-id E001 --name "Alice"
    python src/main.py all    --employee-id E001 --name "Alice"
"""

import argparse
import sys

import scoring
import utils

PLATFORM_DESCRIPTION = "Local data processing and automated testing platform"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=PLATFORM_DESCRIPTION,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{scoring.PLATFORM_NAME} {scoring.PLATFORM_VERSION}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    commands = {
        "demo": "Run example calls of every processing function",
        "test": "Run all unit tests in tests/",
        "score": "Run tests and generate a scored report",
        "all": "Run demo, tests, and scoring in one step",
    }
    for name, help_text in commands.items():
        sub = subparsers.add_parser(name, help=help_text, description=help_text)
        sub.add_argument(
            "--employee-id",
            default="anonymous",
            help="Employee ID used to identify the submission (default: anonymous)",
        )
        sub.add_argument(
            "--name",
            default="anonymous",
            help="User name used to identify the submission (default: anonymous)",
        )
    return parser


def run_demo() -> None:
    print("== Data processing demo ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))
    print("filter_data([1, -2, 3, -4], lambda x: x > 0) =",
          utils.filter_data([1, -2, 3, -4], lambda x: x > 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique([1, 2, 2, 3, 1]) =", utils.extract_unique([1, 2, 2, 3, 1]))
    print("recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y') =",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}))


def run_score(employee_id: str, name: str) -> int:
    report, path = scoring.run_scoring(employee_id, name)
    print(scoring.format_report(report))
    print(f"Report saved to: {path}")
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        return 0 if scoring.run_test_suite() else 1

    if args.command == "score":
        return run_score(args.employee_id, args.name)

    if args.command == "all":
        run_demo()
        print()
        tests_ok = scoring.run_test_suite()
        print()
        run_score(args.employee_id, args.name)
        return 0 if tests_ok else 1

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
