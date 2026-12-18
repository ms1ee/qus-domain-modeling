"""Command-line entry point.

Examples:
    python -m src --user-id E001 --name Alice all
    python -m src test
    python -m src score --output-dir reports
    python -m src demo
"""

import argparse
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import utils  # noqa: E402  (import after path setup)
import scoring  # noqa: E402

PROJECT_ROOT = os.path.dirname(_SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")


def _build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--user-id", "--employee-id", dest="user_id",
        default=argparse.SUPPRESS, help="Employee ID or user identifier",
    )
    common.add_argument(
        "--name", dest="name", default=argparse.SUPPRESS,
        help="User name for result archiving",
    )

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
        parents=[common],
    )
    parser.set_defaults(user_id=None, name=None)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    sub.add_parser("all", parents=[common],
                   help="Run demo, all tests and scoring (default)")
    sub.add_parser("test", parents=[common], help="Run all unit tests")
    score = sub.add_parser("score", parents=[common],
                           help="Run tests and output score report")
    score.add_argument("--output-dir", default=None,
                       help="Directory for the JSON score report")
    sub.add_parser("demo", parents=[common], help="Show example usage of utils")
    return parser


def _print_identity(args, out):
    if args.user_id or args.name:
        out.write(f"Submitted by: {args.name or '-'} (ID: {args.user_id or '-'})\n")


def _run_demo(out):
    out.write("== Demo ==\n")
    out.write(f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}\n")
    out.write(
        "filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) = "
        f"{utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)}\n"
    )
    add10 = utils.create_adder(10)
    out.write(f"create_adder(10)(5) = {add10(5)}\n")
    out.write(
        "extract_unique([3, 1, 3, 2, 1]) = "
        f"{utils.extract_unique([3, 1, 3, 2, 1])}\n"
    )
    out.write(
        "recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 'X') = "
        f"{utils.recursive_replace({'a': [1, 2, {'b': 2}]}, 2, 'X')}\n"
    )
    out.write(
        "batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) = "
        f"{utils.batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})}\n"
    )
    return 0


def _run_tests(out):
    out.write("== Unit Tests ==\n")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(stream=out, verbosity=1).run(suite)
    return 0 if result.wasSuccessful() else 1


def _run_score(args, out, output_dir=None):
    identity = {"user_id": args.user_id, "name": args.name}
    scoring.run_scoring(identity=identity, output_dir=output_dir, stream=out)
    return 0


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    out = sys.stdout
    command = args.command or "all"

    _print_identity(args, out)

    if command == "demo":
        return _run_demo(out)
    if command == "test":
        return _run_tests(out)
    if command == "score":
        return _run_score(args, out, getattr(args, "output_dir", None))
    if command == "all":
        code = _run_demo(out)
        code = max(code, _run_tests(out))
        scoring_code = _run_score(args, out)
        return max(code, scoring_code)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
