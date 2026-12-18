"""Command-line entry point of the data processing and testing platform.

Usage examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py --id E1001 --name Alice all
    python src/main.py run                   # run demo operations only
    python src/main.py test                  # run unit tests only
    python src/main.py score                 # run tests and produce score report
"""

import argparse
import json
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
import score  # noqa: E402

COMMANDS = ("all", "run", "test", "score")


def print_identity(user_id, user_name):
    print(f"User ID  : {user_id or '-'}")
    print(f"User Name: {user_name or '-'}")
    print("-" * 60)


def run_demo():
    """Execute every utility function on sample data and print results."""
    print("== Demo of data processing operations ==")
    results = {
        "compare_numbers(3, 5)": utils.compare_numbers(3, 5),
        "compare_numbers(5, 5)": utils.compare_numbers(5, 5),
        "compare_numbers(7, 5)": utils.compare_numbers(7, 5),
        "filter_data([1..10], x % 2 == 0)": utils.filter_data(
            range(1, 11), lambda x: x % 2 == 0
        ),
        "create_adder(10)(5)": utils.create_adder(10)(5),
        "extract_unique(['a','b','a','c','b','d'])": utils.extract_unique(
            ["a", "b", "a", "c", "b", "d"]
        ),
        "recursive_replace(nested, 'old', 'new')": utils.recursive_replace(
            {"name": "old", "items": ["old", {"deep": "old"}, "keep"]}, "old", "new"
        ),
        "batch_map_replace(nested, mapping)": utils.batch_map_replace(
            ["US", {"country": "CN"}, ["JP", "XX"]],
            {"US": "United States", "CN": "China", "JP": "Japan"},
        ),
    }
    print(json.dumps(results, ensure_ascii=False, indent=2, default=str))
    return 0


def run_tests():
    """Discover and run all unit tests in tests/. Returns True if all passed."""
    print("== Unit tests ==")
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern="test_*.py",
        top_level_dir=str(TESTS_DIR),
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def run_score(user_id, user_name):
    print("== Local score ==")
    score.run_scoring(user_id=user_id, user_name=user_name)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--id", dest="user_id", default="",
                        help="User identity, e.g. employee ID")
    parser.add_argument("--name", dest="user_name", default="",
                        help="User name")
    parser.add_argument("command", nargs="?", default="all", choices=COMMANDS,
                        help="all: run/test/score (default); run: demo; "
                             "test: unit tests; score: tests + score report")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    print_identity(args.user_id, args.user_name)

    if args.command == "run":
        return run_demo()

    if args.command == "test":
        return 0 if run_tests() else 1

    if args.command == "score":
        return run_score(args.user_id, args.user_name)

    # "all"
    run_demo()
    print()
    tests_ok = run_tests()
    print()
    run_score(args.user_id, args.user_name)
    return 0 if tests_ok else 1


if __name__ == "__main__":
    sys.exit(main())
