"""Command-line interface for the platform."""

import argparse
import sys

from src import platform_info, scoring
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)

COMMANDS = ("run", "demo", "test", "score", "info")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=COMMANDS,
        help=(
            "run: demo + tests + score (default); demo: show function examples; "
            "test: run unit tests; score: run tests and output score report; "
            "info: show platform information"
        ),
    )
    parser.add_argument("--user-id", dest="user_id", default=None, help="Employee ID")
    parser.add_argument("--name", dest="name", default=None, help="User name")
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=["text", "json"],
        default="text",
        help="Score report output format",
    )
    parser.add_argument(
        "--output",
        dest="output",
        default=None,
        help="Optional file path to archive the score report",
    )
    return parser


def run_demo():
    """Print examples of every data processing function."""
    print("Numeric comparison:")
    print("  compare_numbers(1, 2) =", compare_numbers(1, 2))
    print("  compare_numbers(2, 2) =", compare_numbers(2, 2))
    print("  compare_numbers(3, 2) =", compare_numbers(3, 2))

    print("Conditional filter:")
    print("  filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("Dynamic adder:")
    add5 = create_adder(5)
    print("  create_adder(5)(10) =", add5(10))

    print("Unique extraction:")
    print("  extract_unique([3, 1, 3, 2, 1]) =", extract_unique([3, 1, 3, 2, 1]))

    print("Recursive replace:")
    print("  recursive_replace({'a': [1, 'x'], 'b': {'c': 'x'}}, 'x', 'y') =",
          recursive_replace({"a": [1, "x"], "b": {"c": "x"}}, "x", "y"))

    print("Batch map & replace:")
    print("  batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
          batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))


def print_info():
    p = platform_info.PLATFORM
    print(f"Name       : {p.name}")
    print(f"Version    : {p.version}")
    print(f"Description: {p.description}")
    for module_name, info in platform_info.MODULES.items():
        print(f"Module {module_name}: {info['description']}")
        for fn in info["functions"]:
            print(f"  - {fn}")


def _summarize_tests(report):
    failed = [r for r in report.results if not r.passed]
    print(f"Tests executed: {len(report.results)}, failed: {len(failed)}")
    for r in failed:
        print(f"FAILED {r.test_id}")
        if r.error_message:
            print(r.error_message)
    return 0 if not failed and report.results else 1


def _emit_report(report, output):
    print(scoring.format_report(report))
    if output:
        scoring.write_report(report, output)
        print(f"Score report archived to: {output}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "info":
        print_info()
        return 0

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        report = scoring.build_report(args.user_id, args.name, args.output_format)
        return _summarize_tests(report)

    if args.command == "score":
        report = scoring.build_report(args.user_id, args.name, args.output_format)
        _emit_report(report, args.output)
        return 0

    # run: demo + tests + score
    run_demo()
    print()
    report = scoring.build_report(args.user_id, args.name, args.output_format)
    _emit_report(report, args.output)
    failed = [r for r in report.results if not r.passed]
    if failed or not report.results:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
