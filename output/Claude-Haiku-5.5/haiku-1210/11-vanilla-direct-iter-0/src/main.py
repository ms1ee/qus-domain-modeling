"""Command-line entry point.

Examples:
    python src/main.py                              # run demo of utilities
    python src/main.py --run-tests                  # run all unit tests
    python src/main.py --score --user-id E001 --name Alice
    python src/main.py --score --archive results    # archive score JSON
"""

import argparse
import datetime
import json
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scorer  # noqa: E402
import utils  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", "--id", dest="user_id", default=None,
                        help="Employee ID or other unique identifier.")
    parser.add_argument("--name", default=None, help="Submitter name.")
    parser.add_argument("--run-tests", action="store_true",
                        help="Run all unit tests in tests/ and report results.")
    parser.add_argument("--score", action="store_true",
                        help="Compute per-module and total scores.")
    parser.add_argument("--archive", metavar="DIR", default=None,
                        help="Write score results as JSON into DIR (requires --score).")
    return parser


def run_demo():
    print("Numeric comparison:", utils.compare_numbers(3, 5), utils.compare_numbers(5, 5),
          utils.compare_numbers(7, 5))
    print("Filter even numbers:", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("Adder(10)(5):", add10(5))
    print("Unique:", utils.extract_unique([3, 1, 3, 2, 1]))
    print("Recursive replace:", utils.recursive_replace(
        {"a": [1, 2, {"b": 2}], "c": 3}, 2, "X"))
    print("Batch map:", utils.batch_map_replace(
        ["red", ["blue", "red"], {"k": "green"}], {"red": "R", "blue": "B"}))


def run_tests():
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=scorer.TESTS_DIR, pattern="test_*.py",
                            top_level_dir=scorer.TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def archive_report(report, directory, user_id, name):
    os.makedirs(directory, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    label = user_id or "anonymous"
    path = os.path.join(directory, f"{label}_{timestamp}.json")
    payload = {
        "user_id": user_id,
        "name": name,
        "timestamp": timestamp,
        "total_score": report["total_score"],
        "modules": report["modules"],
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"Submitted by: id={args.user_id or '-'} name={args.name or '-'}")

    if args.run_tests:
        return run_tests()

    if args.score:
        report = scorer.compute_scores()
        print(scorer.format_report(report))
        if args.archive:
            path = archive_report(report, args.archive, args.user_id, args.name)
            print(f"Results archived to: {path}")
        return 0 if report["all_passed"] else 1

    run_demo()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
