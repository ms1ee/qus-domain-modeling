"""Command-line entry point.

Examples:
    python -m src.main                      # demo + tests + score (all)
    python -m src.main --test               # run unit tests
    python -m src.main --score --user-id E001 --name "Alice"
    python -m src.main --demo
"""

import argparse
import datetime
import json
import os
import re
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
for _path in (ROOT_DIR, SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from src import utils  # noqa: E402
from src import scorer  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument("--user-id", dest="user_id", default="", help="Employee ID or identifier")
    parser.add_argument("--name", default="", help="User name")
    parser.add_argument("--demo", action="store_true", help="Run demonstration of all functions")
    parser.add_argument("--test", action="store_true", help="Run unit tests")
    parser.add_argument("--score", action="store_true", help="Run tests and output detailed scores")
    parser.add_argument(
        "--tests-dir", dest="tests_dir", default=os.path.join(ROOT_DIR, "tests"),
        help="Directory containing unit tests",
    )
    parser.add_argument(
        "--output-dir", dest="output_dir", default=os.path.join(ROOT_DIR, "reports"),
        help="Directory for archived JSON reports",
    )
    return parser.parse_args(argv)


def run_demo():
    print("--- Demo: Data Processing Module ---")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4,5], even) =",
          utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "DEV", "paths": ["/DEV/a", "/DEV/b"], "nested": {"name": "DEV"}}
    print("recursive_replace(config, 'DEV', 'PROD') =",
          utils.recursive_replace(config, "DEV", "PROD"))
    print("batch_map_replace(['cat','dog','fish'], {'cat':'kitty','dog':'puppy'}) =",
          utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "kitty", "dog": "puppy"}))


def _safe_name(text):
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", text).strip("_")
    return cleaned or "anonymous"


def archive_report(report, identity, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{_safe_name(identity.get('user_id') or 'anonymous')}_{timestamp}.json"
    path = os.path.join(output_dir, filename)
    payload = {"identity": identity, "timestamp": timestamp, "report": report}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def main(argv=None):
    args = parse_args(argv)
    identity = {"user_id": args.user_id, "name": args.name}
    if args.user_id or args.name:
        print(f"User ID: {args.user_id or '-'}  Name: {args.name or '-'}")

    run_all = not (args.demo or args.test or args.score)
    exit_code = 0

    if args.demo or run_all:
        run_demo()

    if args.test or args.score or run_all:
        report = scorer.run_scoring(args.tests_dir)
        if args.score or run_all:
            print(scorer.format_report(report, identity))
            archived = archive_report(report, identity, args.output_dir)
            print(f"Report archived to: {archived}")
        else:
            status = "PASSED" if report["all_passed"] else "FAILED"
            print(f"Tests {status}: run={report['tests_run']} "
                  f"failures={report['failures']} errors={report['errors']}")
        if not report["all_passed"]:
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
