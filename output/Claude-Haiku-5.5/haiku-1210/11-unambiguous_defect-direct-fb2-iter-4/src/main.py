"""Command-line entry point.

Examples:
    python src/main.py --user-id E001 --name Alice
    python src/main.py --demo
    python src/main.py --no-report --user-id E001
"""

import argparse
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SRC_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Execute every public function with sample inputs and print results."""
    print("compare_numbers(1, 2) ->", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) ->", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) ->", utils.compare_numbers(3, 2))
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) ->", add5(10))
    print("extract_unique([1, 2, 1, 3, 2]) ->", utils.extract_unique([1, 2, 1, 3, 2]))
    print("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) ->",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['cat', 'dog'], {'cat': 'feline'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline"}))


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run data processing demo and automated tests with local scoring."
    )
    parser.add_argument("--user-id", default="anonymous",
                        help="Employee ID or user identifier for result archiving")
    parser.add_argument("--name", default="anonymous",
                        help="Name of the submitter")
    parser.add_argument("--tests-dir", default=os.path.join(_ROOT_DIR, "tests"),
                        help="Directory containing test_*.py files")
    parser.add_argument("--reports-dir", default=os.path.join(_ROOT_DIR, "reports"),
                        help="Directory where JSON score reports are saved")
    parser.add_argument("--no-report", action="store_true",
                        help="Do not save a JSON report file")
    parser.add_argument("--demo", action="store_true",
                        help="Only run the function demo, skip tests")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.demo:
        run_demo()
        return 0

    run_demo()
    print()

    try:
        report = scoring.run_all(args.tests_dir)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(scoring.format_report(report, args.user_id, args.name))

    if not args.no_report:
        path = scoring.save_report(report, args.reports_dir, args.user_id, args.name)
        print(f"Report saved to: {path}")

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
