"""Command-line entry point.

Examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py --name "Alice" --id E1001 --mode test
    python src/main.py --mode demo
    python src/main.py --report reports/result.json
"""

import argparse
import datetime
import json
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Exercise every data processing function and print the results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))

    print("\n== Conditional Filter ==")
    records = [3, -1, 8, 0, 12]
    print("filter positives:", utils.filter_data(records, lambda x: x > 0))

    print("\n== Dynamic Adder Generator ==")
    add10 = utils.create_adder(10)
    print("add10(5) =", add10(5))

    print("\n== Unique List Extractor ==")
    print("extract_unique:", utils.extract_unique(["a", "b", "a", "c", "b"]))

    print("\n== Recursive Replacer ==")
    config = {"host": "$ENV", "ports": ["$ENV", 80], "nested": {"k": "$ENV"}}
    print("recursive_replace:",
          utils.recursive_replace(config, "$ENV", "localhost"))

    print("\n== Batch Mapper & Replacer ==")
    labels = {"u1": "Alice", "u2": ["u1", "u9"]}
    print("batch_map_replace:",
          utils.batch_map_replace(labels, {"u1": "EMP-1", "u9": "EMP-9"}))
    print()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument("--name", default="anonymous",
                        help="submitter name for result archiving")
    parser.add_argument("--id", dest="user_id", default="unknown",
                        help="submitter identifier (e.g. employee ID)")
    parser.add_argument("--mode", choices=["all", "demo", "test"], default="all",
                        help="all: demo + tests; demo: only demo; test: only tests and scoring")
    parser.add_argument("--tests-dir", default=scoring.DEFAULT_TESTS_DIR,
                        help="directory containing test_*.py files")
    parser.add_argument("--report", default=None,
                        help="optional path to write a JSON report")
    args = parser.parse_args(argv)

    exit_code = 0
    report = {
        "name": args.name,
        "id": args.user_id,
        "mode": args.mode,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
    }

    if args.mode in ("all", "demo"):
        run_demo()

    if args.mode in ("all", "test"):
        result = scoring.evaluate(args.tests_dir)
        print(scoring.format_report(result, args.name, args.user_id))
        report.update(result)
        if result["total_failed"] or result["total_tests"] == 0:
            exit_code = 1

    if args.report:
        report_dir = os.path.dirname(os.path.abspath(args.report))
        os.makedirs(report_dir, exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        print(f"JSON report written to {args.report}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
