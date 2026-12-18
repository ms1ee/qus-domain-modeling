"""Command-line entry point.

Usage:
    python src/main.py [--user-id ID] [--name NAME] [demo|test|score|all] [--output FILE]

Without a command, 'all' is executed (demo + tests + score).
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def _print_identity(args) -> None:
    if args.name or args.user_id:
        print(f"Submitter: name={args.name or '-'}, user_id={args.user_id or '-'}")


def run_demo(args) -> int:
    """Run a demonstration of every data processing function."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("== Conditional Filter ==")
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("== Unique List Extractor ==")
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("== Recursive Replacer ==")
    config = {"a": "TODO", "b": ["TODO", {"c": "TODO"}], "d": 1}
    print("recursive_replace(config, 'TODO', 'DONE') =",
          utils.recursive_replace(config, "TODO", "DONE"))

    print("== Batch Mapper & Replacer ==")
    print("batch_map_replace(['cat','dog','cat'], {'cat':'feline'}) =",
          utils.batch_map_replace(["cat", "dog", "cat"], {"cat": "feline"}))
    return 0


def run_tests(args) -> int:
    """Run all unit tests in tests/ with verbose output."""
    if not os.path.isdir(TESTS_DIR):
        print(f"tests directory not found: {TESTS_DIR}", file=sys.stderr)
        return 1
    _print_identity(args)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(args) -> int:
    """Compute and print the local score report; optionally save it as JSON."""
    try:
        report = scoring.build_report(TESTS_DIR, user_id=args.user_id, name=args.name)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(scoring.format_report(report))
    if getattr(args, "output", None):
        scoring.save_report(report, args.output)
        print(f"Report saved to {args.output}")
    return 0


def run_all(args) -> int:
    """Run demo, tests and scoring in one go."""
    run_demo(args)
    print()
    test_rc = run_tests(args)
    print()
    score_rc = run_score(args)
    return 0 if test_rc == 0 and score_rc == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--user-id", default=None, help="Submitter identifier (e.g. employee ID)")
    parser.add_argument("--name", default=None, help="Submitter name")
    parser.set_defaults(func=run_all)

    subparsers = parser.add_subparsers(dest="command")

    def add_identity(sub: argparse.ArgumentParser) -> None:
        # SUPPRESS keeps values given on the top-level parser from being overwritten.
        sub.add_argument("--user-id", default=argparse.SUPPRESS, help="Submitter identifier")
        sub.add_argument("--name", default=argparse.SUPPRESS, help="Submitter name")

    demo_p = subparsers.add_parser("demo", help="Run demonstrations of all functions")
    add_identity(demo_p)
    demo_p.set_defaults(func=run_demo)

    test_p = subparsers.add_parser("test", help="Run all unit tests")
    add_identity(test_p)
    test_p.set_defaults(func=run_tests)

    score_p = subparsers.add_parser("score", help="Compute local score report")
    add_identity(score_p)
    score_p.add_argument("--output", default=None, help="Save the report as JSON to this path")
    score_p.set_defaults(func=run_score)

    all_p = subparsers.add_parser("all", help="Run demo, tests and scoring")
    add_identity(all_p)
    all_p.add_argument("--output", default=None, help="Save the report as JSON to this path")
    all_p.set_defaults(func=run_all)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "output"):
        args.output = None
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
