"""Command-line entry point.

Examples:
    python src/main.py                       # run demo, tests, and scoring
    python src/main.py demo
    python src/main.py test
    python src/main.py score --user-id E1001 --name "Alice" --output reports/out.json
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import scoring  # noqa: E402


def run_demo():
    """Print examples of every data processing function."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(3.5, 1) =", utils.compare_numbers(3.5, 1))

    print("\n== Conditional Filter ==")
    print("filter_data(range(10), lambda x: x % 3 == 0) =",
          utils.filter_data(range(10), lambda x: x % 3 == 0))

    print("\n== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("\n== Unique List Extractor ==")
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("extract_unique([[1], [1], [2]]) =", utils.extract_unique([[1], [1], [2]]))

    print("\n== Recursive Replacer ==")
    config = {"a": "{x}", "b": ["{x}", {"c": "{x}"}]}
    print("recursive_replace(config, '{x}', 'X') =",
          utils.recursive_replace(config, "{x}", "X"))

    print("\n== Batch Mapper & Replacer ==")
    print("batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'}) =",
          utils.batch_map_replace(["red", "blue"], {"red": "R", "blue": "B"}))


def build_parser():
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--user-id", dest="user_id", default=None,
                          help="employee ID or other identifier for archiving")
    identity.add_argument("--name", default=None, help="user name for archiving")

    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.",
        parents=[identity],
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("demo", parents=[identity], help="run function demonstrations")
    sub.add_parser("test", parents=[identity], help="run unit tests")

    score_parser = sub.add_parser("score", parents=[identity],
                                  help="run tests and produce a score report")
    score_parser.add_argument("--output", default=None,
                              help="path of the JSON report to write")

    sub.add_parser("all", parents=[identity],
                   help="run demo, tests, and scoring (default)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if args.user_id or args.name:
        print(f"Submitter: {args.user_id or '-'} {args.name or ''}".rstrip())

    if command == "demo":
        run_demo()
        return 0

    if command == "test":
        return 0 if scoring.run_unit_tests(verbosity=2) else 1

    if command == "score":
        report = scoring.run_scoring(
            user_id=args.user_id, name=args.name, output_path=args.output
        )
        return 0 if report["total_passed"] == report["total_tests"] else 1

    # command == "all"
    run_demo()
    print()
    passed = scoring.run_unit_tests(verbosity=2)
    print()
    report = scoring.run_scoring(user_id=args.user_id, name=args.name)
    return 0 if passed and report["total_passed"] == report["total_tests"] else 1


if __name__ == "__main__":
    sys.exit(main())
