"""Command-line entry point of the data processing and testing platform.

Examples:
    python src/main.py                      # same as "all"
    python src/main.py --id E001 --name Alice all
    python src/main.py demo
    python src/main.py test
    python src/main.py score --id E001 --name Alice
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import score  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Demonstrate every data processing function with sample data."""
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)      ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)      ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7.5, 2)    ->", utils.compare_numbers(7.5, 2))

    values = [1, -2, 3, -4, 5]
    print("filter_data(positives)     ->", utils.filter_data(values, lambda x: x > 0))

    add10 = utils.create_adder(10)
    print("create_adder(10)(5)        ->", add10(5))

    print("extract_unique([1,2,1,3,2]) ->", utils.extract_unique([1, 2, 1, 3, 2]))

    nested = {"a": ["x", {"b": "x"}], "c": "x", "d": "y"}
    print("recursive_replace(nested)  ->", utils.recursive_replace(nested, "x", "X"))

    mapping = {"cat": "dog", "dog": "cat"}
    print("batch_map_replace(list)    ->", utils.batch_map_replace(["cat", "dog", "bird"], mapping))
    print("batch_map_replace(dict)    ->", utils.batch_map_replace({"p": "cat", "q": "fish"}, mapping))
    print("batch_map_replace(single)  ->", utils.batch_map_replace("dog", mapping))
    return 0


def build_parser():
    common_default = argparse.ArgumentParser(add_help=False)
    common_default.add_argument("--id", dest="user_id", default="anonymous",
                                help="Employee ID or user identifier")
    common_default.add_argument("--name", dest="name", default="anonymous",
                                help="User name")

    # Subcommand parsers must not overwrite identity values given before the subcommand.
    common_sub = argparse.ArgumentParser(add_help=False)
    common_sub.add_argument("--id", dest="user_id", default=argparse.SUPPRESS,
                            help="Employee ID or user identifier")
    common_sub.add_argument("--name", dest="name", default=argparse.SUPPRESS,
                            help="User name")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Localized data processing and automated testing platform.",
        parents=[common_default],
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", parents=[common_sub], help="Run the data processing demo")
    sub.add_parser("test", parents=[common_sub], help="Run all unit tests")
    sub.add_parser("score", parents=[common_sub], help="Run tests and produce a score report")
    sub.add_parser("all", parents=[common_sub], help="Demo, tests and score report (default)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    user_id = getattr(args, "user_id", "anonymous")
    name = getattr(args, "name", "anonymous")

    print("User: {} ({})".format(name, user_id))

    if command == "demo":
        return run_demo()
    if command == "test":
        return 0 if score.run_tests() else 1
    if command == "score":
        score.run_scoring(user_id, name)
        return 0
    # "all"
    run_demo()
    print()
    tests_ok = score.run_tests()
    print()
    score.run_scoring(user_id, name)
    return 0 if tests_ok else 1


if __name__ == "__main__":
    sys.exit(main())
