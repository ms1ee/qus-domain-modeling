"""Command-line interface for the platform.

Examples:
    python -m src                                  # run demo, tests and scoring
    python -m src --employee-id E001 --name Alice  # identity-marked submission
    python -m src --no-demo --output reports/score.json
"""

import argparse
import sys

try:
    from . import utils
    from .scoring import TESTS_DIR, build_report, save_report, score_all
except ImportError:  # pragma: no cover - direct execution fallback
    import os

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src import utils
    from src.scoring import TESTS_DIR, build_report, save_report, score_all


def run_demo():
    """Execute every utility function once and print the results."""
    print("Demo of utils functions:")
    print("  compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("  compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("  compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("  filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("  create_adder(10)(5)              ->", add10(5))
    print("  extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("  recursive_replace(nested, 1, 'X') ->",
          utils.recursive_replace({"a": [1, {"b": 1}], "c": 2}, 1, "X"))
    print("  batch_map_replace(['cat','dog'], {'cat':'kitten'}) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "kitten"}))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", "--id", dest="employee_id", default=None,
                        help="Employee ID used to mark the submission.")
    parser.add_argument("--name", default=None, help="Submitter name.")
    parser.add_argument("--output", default=None,
                        help="Optional path to save the JSON score report.")
    parser.add_argument("--no-demo", action="store_true",
                        help="Skip the function demo and only run tests and scoring.")
    parser.add_argument("--tests-dir", default=TESTS_DIR,
                        help="Directory containing test_<module>.py files.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if not args.no_demo:
        run_demo()
        print()

    report = score_all(args.tests_dir)
    print(build_report(report, args.employee_id, args.name))

    if args.output:
        path = save_report(report, args.output, args.employee_id, args.name)
        print(f"Report saved to: {path}")

    all_passed = bool(report["modules"]) and all(
        m["failed"] == 0 and m["error"] is None and m["total"] > 0
        for m in report["modules"]
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
