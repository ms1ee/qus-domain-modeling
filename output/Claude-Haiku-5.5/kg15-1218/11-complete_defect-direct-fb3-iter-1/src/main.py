"""Command-line entry point.

Usage (from the project root):
    python -m src.main run   [--user-id ID] [--user-name NAME] [--output FILE]
    python -m src.main test
    python -m src.main score [--user-id ID] [--user-name NAME] [--output FILE]
    python -m src.main demo
"""

import argparse
import sys

from src import utils
from src import score as score_module


def _run_demo(stream):
    stream.write("Data processing demo\n")
    stream.write("-" * 40 + "\n")
    stream.write(f"compare_numbers(3, 5)            -> {utils.compare_numbers(3, 5)}\n")
    stream.write(f"compare_numbers(2.5, 2.5)        -> {utils.compare_numbers(2.5, 2.5)}\n")
    stream.write(f"filter_data([1..6], even)        -> "
                 f"{utils.filter_data(list(range(1, 7)), lambda x: x % 2 == 0)}\n")
    add_five = utils.create_adder(5)
    stream.write(f"create_adder(5)(10)              -> {add_five(10)}\n")
    stream.write(f"extract_unique([3,1,3,2,1])      -> {utils.extract_unique([3, 1, 3, 2, 1])}\n")
    stream.write(f"recursive_replace(nested, 'x','y')-> "
                 f"{utils.recursive_replace({'a': ['x', {'b': 'x'}]}, 'x', 'y')}\n")
    stream.write(f"batch_map_replace(list, map)     -> "
                 f"{utils.batch_map_replace(['cat', 'dog', 'fish'], {'cat': 'feline', 'dog': 'canine'})}\n")
    stream.write("-" * 40 + "\n")


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.main",
        description="Data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_identity_args(sub):
        sub.add_argument("--user-id", dest="user_id", default=None,
                         help="Employee ID or other identifier for result archiving")
        sub.add_argument("--user-name", dest="user_name", default=None,
                         help="User name for result archiving")
        sub.add_argument("--output", dest="output", default=None,
                         help="Path of a JSON file to save the score report")

    run_parser = subparsers.add_parser("run", help="Run demo, all tests, and produce the score report")
    add_identity_args(run_parser)

    subparsers.add_parser("test", help="Run all unit tests with detailed output")

    score_parser = subparsers.add_parser("score", help="Produce the local score report")
    add_identity_args(score_parser)

    subparsers.add_parser("demo", help="Show example usage of the data processing functions")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        _run_demo(sys.stdout)
        return 0

    if args.command == "test":
        return score_module.run_tests(verbosity=2)

    if args.command == "score":
        report = score_module.run_scoring(
            user_id=args.user_id,
            user_name=args.user_name,
            output_path=args.output,
        )
        return _exit_code(report)

    if args.command == "run":
        _run_demo(sys.stdout)
        sys.stdout.write("\n")
        report = score_module.run_scoring(
            user_id=args.user_id,
            user_name=args.user_name,
            output_path=args.output,
        )
        return _exit_code(report)

    parser.print_help()
    return 1


def _exit_code(report):
    if report.get("error"):
        return 1
    if report["total_tests"] == 0:
        return 1
    return 0 if report["passed_tests"] == report["total_tests"] else 1


if __name__ == "__main__":
    sys.exit(main())
