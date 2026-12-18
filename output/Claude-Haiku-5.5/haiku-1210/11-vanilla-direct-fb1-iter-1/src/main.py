"""Command-line entry point.

Usage examples:
    python src/main.py --id E1001 --name "Alice"
    python src/main.py --id E1001 --name "Alice" --report-json reports/alice.json
    python src/main.py --skip-tests
    python src/main.py --skip-demo
"""

import argparse
import datetime
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import scorer  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Print a short demonstration of every utility function."""
    print("--- Data Processing Demo ---")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))
    print(
        "filter_data([1,2,3,4], even) =",
        utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0),
    )
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique(['a','b','a','c','b']) =",
          utils.extract_unique(["a", "b", "a", "c", "b"]))
    print(
        "recursive_replace({'k': [1, {'x': 1}]}, 1, 0) =",
        utils.recursive_replace({"k": [1, {"x": 1}]}, 1, 0),
    )
    print(
        "batch_map_replace(['cat','dog'], {'cat':'feline','dog':'canine'}) =",
        utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}),
    )
    print()


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--id", dest="user_id", help="employee ID / submitter ID")
    parser.add_argument("--name", dest="user_name", help="submitter name")
    parser.add_argument(
        "--report-json",
        dest="report_json",
        help="path to save the score report as JSON (archived with identity)",
    )
    parser.add_argument(
        "--skip-demo", action="store_true", help="do not run the function demo"
    )
    parser.add_argument(
        "--skip-tests", action="store_true", help="do not run the unit tests/scoring"
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    identity = {}
    if args.user_id:
        identity["id"] = args.user_id
    if args.user_name:
        identity["name"] = args.user_name
    if identity:
        identity["submitted_at"] = datetime.datetime.now().isoformat(
            timespec="seconds"
        )
        print("Submitter: " + ", ".join(f"{k}={v}" for k, v in identity.items()))
        print()

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    summary = scorer.run_scoring()
    print(scorer.format_report(summary, identity or None))

    if args.report_json:
        scorer.save_json(summary, args.report_json, identity or None)
        print(f"Report saved to: {args.report_json}")

    return 0 if summary["passed_tests"] == summary["total_tests"] else 1


if __name__ == "__main__":
    sys.exit(main())
