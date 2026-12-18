"""Command-line interface for the data processing and testing platform.

Usage examples (from the project root):
    python src/cli.py                       # run demo, tests and scoring
    python src/cli.py --user-id E001 --name Alice all
    python src/cli.py run                   # demo of all functions
    python src/cli.py test                  # run unit tests only
    python src/cli.py score --output reports/score.json
"""

import argparse
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
_TESTS_DIR = os.path.join(_PROJECT_ROOT, "tests")

if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other identifier for result archiving.")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name of the submitter.")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("all", help="Run demo, unit tests and scoring (default).")
    sub.add_parser("run", help="Demonstrate all data processing functions.")
    sub.add_parser("test", help="Run all unit tests.")

    p_score = sub.add_parser("score", help="Run tests and output a score report.")
    p_score.add_argument("--output", default=None,
                         help="Path of the JSON report. Defaults to reports/score_<user-id>.json "
                              "when --user-id is given.")
    parser.set_defaults(command="all")
    return parser


def run_demo() -> None:
    """Print a demonstration of every data processing function."""
    print("== Numeric comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("== Conditional filter ==")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic adder ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("== Unique extractor ==")
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("== Recursive replacer ==")
    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested, 1, 'X') =",
          utils.recursive_replace(nested, 1, "X"))

    print("== Batch mapper & replacer ==")
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))


def run_tests() -> bool:
    """Run unit tests from tests/ and return True if all passed."""
    if not os.path.isdir(_TESTS_DIR):
        print(f"No tests directory found at {_TESTS_DIR}")
        return False
    if _SRC_DIR not in sys.path:
        sys.path.insert(0, _SRC_DIR)
    if _TESTS_DIR not in sys.path:
        sys.path.insert(0, _TESTS_DIR)
    suite = unittest.TestLoader().discover(
        start_dir=_TESTS_DIR, pattern="test_*.py", top_level_dir=_TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(user_id, name, output):
    """Compute scores, print the report and optionally archive it."""
    report = scoring.run_scoring(_PROJECT_ROOT, _TESTS_DIR, user_id, name)
    print(scoring.format_report(report))

    if output is None and user_id:
        output = os.path.join(_PROJECT_ROOT, "reports", f"score_{user_id}.json")
    if output:
        path = scoring.save_report(report, output)
        print(f"Report saved to {path}")
    return report


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"Submitter: name={args.name or '-'} id={args.user_id or '-'}")

    command = args.command or "all"

    if command == "run":
        run_demo()
        return 0
    if command == "test":
        return 0 if run_tests() else 1
    if command == "score":
        run_score(args.user_id, args.name, getattr(args, "output", None))
        return 0
    # command == "all"
    run_demo()
    print()
    passed = run_tests()
    print()
    run_score(args.user_id, args.name, None)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
