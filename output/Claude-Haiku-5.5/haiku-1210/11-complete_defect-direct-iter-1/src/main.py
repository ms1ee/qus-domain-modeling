"""Command-line entry point.

Usage (from the project root):
    python -m src.main [--user-id ID] [--name NAME] {demo,test,score,all}
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from utils import (  # noqa: E402
    compare_numbers,
    filter_data,
    create_adder,
    extract_unique,
    recursive_replace,
    batch_map_replace,
)
import scoring  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other identifier for result archiving")
    parser.add_argument("--name", default="anonymous",
                        help="Name of the submitter")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="Run example usages of all utilities")
    sub.add_parser("test", help="Run all unit tests")
    sub.add_parser("score", help="Run tests per module and output scores")
    sub.add_parser("all", help="Run tests and then the scoring report")
    return parser


def cmd_demo():
    print("compare_numbers(3, 5) =", compare_numbers(3, 5))
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique([3, 1, 3, 2, 1]) =", extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 20) =",
          recursive_replace({"a": [1, 2, {"b": 2}]}, 2, 20))
    print("batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'kitty', 'dog': 'puppy'}) =",
          batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}))
    return 0


def cmd_test():
    ok = scoring.run_all_tests()
    return 0 if ok else 1


def cmd_score(args):
    scoring.run_scoring(user_id=args.user_id, name=args.name)
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    print(f"Submitter: {args.name} | ID: {args.user_id}")

    if args.command == "demo":
        return cmd_demo()
    if args.command == "test":
        return cmd_test()
    if args.command == "score":
        return cmd_score(args)
    if args.command == "all":
        code = cmd_test()
        cmd_score(args)
        return code
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
