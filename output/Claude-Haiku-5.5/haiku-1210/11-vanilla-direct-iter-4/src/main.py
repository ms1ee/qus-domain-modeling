"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py                       # demo + tests + score
    python src/main.py --command test        # verbose unit tests only
    python src/main.py --command score --id E001 --name Alice
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scorer  # noqa: E402
import utils  # noqa: E402


def run_demo():
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5) ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) ->", add10(5))
    print("extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))
    template = {"a": "x", "b": ["x", {"c": "x"}], "d": 1}
    print("recursive_replace(template, 'x', 'y') ->",
          utils.recursive_replace(template, "x", "y"))
    print("batch_map_replace(['cat','dog'], {'cat':'feline','dog':'canine'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    print()


def run_tests():
    print("== Unit Tests ==")
    tests_dir = scorer.TESTS_DIR
    if not os.path.isdir(tests_dir):
        print(f"No tests directory found at {tests_dir}")
        return False
    suite = unittest.defaultTestLoader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print()
    return result.wasSuccessful()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform (CLI)."
    )
    parser.add_argument(
        "--command",
        choices=["all", "demo", "test", "score"],
        default="all",
        help="Which action to run (default: all)",
    )
    parser.add_argument("--id", dest="user_id", default=None, help="Employee ID")
    parser.add_argument("--name", dest="name", default=None, help="Employee name")
    parser.add_argument("--no-save", action="store_true", help="Do not write JSON score report")
    args = parser.parse_args(argv)

    exit_code = 0
    if args.command in ("all", "demo"):
        run_demo()
    if args.command in ("all", "test"):
        if not run_tests():
            exit_code = 1
    if args.command in ("all", "score"):
        report = scorer.run_scoring(args.user_id, args.name, write_report=not args.no_save)
        if report["total_score"] < 100:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
