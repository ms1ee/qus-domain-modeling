"""Command-line entry point.

Usage examples:
    python -m src.main --user-id E001 --user-name Alice
    python -m src.main --test --min-score 80
    python -m src.main --demo
"""

import argparse
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from src import scoring  # noqa: E402
from src import utils  # noqa: E402


def run_demo():
    """Print sample outputs of every data processing function."""
    print("compare_numbers(1, 2) ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) ->", utils.compare_numbers(3, 2))

    evens = utils.filter_data(range(10), lambda x: x % 2 == 0)
    print("filter_data(range(10), even) ->", evens)

    add5 = utils.create_adder(5)
    print("create_adder(5)(10) ->", add5(10))

    print("extract_unique([3, 1, 3, 2, 1]) ->",
          utils.extract_unique([3, 1, 3, 2, 1]))

    nested = {"a": [1, {"b": 1}], "c": (1, 2)}
    print("recursive_replace(nested, 1, 'X') ->",
          utils.recursive_replace(nested, 1, "X"))

    print("batch_map_replace(['red', 'blue'], {'red': 'R', 'blue': 'B'}) ->",
          utils.batch_map_replace(["red", "blue"], {"red": "R", "blue": "B"}))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or other unique identifier.")
    parser.add_argument("--user-name", default="anonymous",
                        help="Name of the submitter.")
    parser.add_argument("--demo", action="store_true",
                        help="Run demonstration of all functions.")
    parser.add_argument("--test", action="store_true",
                        help="Run unit tests and compute the score.")
    parser.add_argument("--tests-dir",
                        default=os.path.join(_REPO_ROOT, "tests"),
                        help="Directory containing unit tests.")
    parser.add_argument("--report-dir",
                        default=os.path.join(_REPO_ROOT, "reports"),
                        help="Directory where score reports are saved.")
    parser.add_argument("--min-score", type=float, default=0.0,
                        help="Exit with status 1 if total score is below this value.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.user_id.strip() or not args.user_name.strip():
        parser.error("--user-id and --user-name must not be empty")

    run_all = not args.demo and not args.test
    exit_code = 0

    if args.demo or run_all:
        run_demo()

    if args.test or run_all:
        report, path, scores = scoring.run_scoring(
            args.tests_dir, args.report_dir,
            args.user_id.strip(), args.user_name.strip())
        print(scores["summary"])
        print(scoring.format_summary(report))
        print(f"Report saved to: {path}")
        if report["total_score"] < args.min_score:
            print(f"Score {report['total_score']:.2f} is below minimum "
                  f"{args.min_score:.2f}", file=sys.stderr)
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
