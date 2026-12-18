"""Command-line entry point.

Usage:
    python -m src.cli [--user-id ID] [--name NAME] [--skip-demo] [--skip-tests]
                      [--report-dir DIR] [--no-archive]
"""

import argparse
import datetime
import json
import os
import re
import sys

from src import utils
from src.scorer import PROJECT_ROOT, format_report, run_scoring


def run_demo(out=print):
    """Execute every data processing function with sample inputs and print results."""
    out("--- Data Processing Demo ---")
    out(f"compare_numbers(3, 7)            -> {utils.compare_numbers(3, 7)}")
    out(f"compare_numbers(7, 7)            -> {utils.compare_numbers(7, 7)}")
    out(f"compare_numbers(9.5, 2)          -> {utils.compare_numbers(9.5, 2)}")
    out(f"filter_data([1,2,3,4], even)     -> {utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)}")
    out(f"create_adder(10)(5)              -> {utils.create_adder(10)(5)}")
    out(f"extract_unique(['a','b','a','c']) -> {utils.extract_unique(['a', 'b', 'a', 'c'])}")
    nested = {"cfg": ["x", {"k": "x"}], "name": "x"}
    out(f"recursive_replace(nested,'x','y')  -> {utils.recursive_replace(nested, 'x', 'y')}")
    out(f"batch_map_replace(['a','b'],{{'a':'A','b':'B'}}) -> "
        f"{utils.batch_map_replace(['a', 'b'], {'a': 'A', 'b': 'B'})}")
    out(f"batch_map_replace(['a','c'],{{'g':['a','c']}})  -> "
        f"{utils.batch_map_replace(['a', 'c'], {'g': ['a', 'c']})}")
    out("--- End of Demo ---")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Run data processing demo, unit tests and local scoring.",
    )
    parser.add_argument("--user-id", default="anonymous", help="user identity, e.g. employee ID")
    parser.add_argument("--name", default="anonymous", help="user display name")
    parser.add_argument("--skip-demo", action="store_true", help="do not run the function demo")
    parser.add_argument("--skip-tests", action="store_true", help="do not run unit tests/scoring")
    parser.add_argument(
        "--report-dir",
        default=os.path.join(PROJECT_ROOT, "reports"),
        help="directory where the JSON report is archived",
    )
    parser.add_argument("--no-archive", action="store_true", help="do not archive the JSON report")
    return parser


def archive_report(report, identity, report_dir):
    """Write the report with identity information to a timestamped JSON file."""
    os.makedirs(report_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", identity["user_id"]) or "anonymous"
    path = os.path.join(report_dir, f"{safe_id}_{timestamp}.json")
    payload = {
        "identity": identity,
        "timestamp": datetime.datetime.now().isoformat(),
        "report": report,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return path


def main(argv=None):
    """Run the platform. Returns 0 on success (all tests passed), 1 otherwise."""
    args = build_parser().parse_args(argv)
    identity = {"user_id": args.user_id, "name": args.name}

    print(f"User ID: {identity['user_id']}    Name: {identity['name']}")

    if not args.skip_demo:
        run_demo()

    if args.skip_tests:
        return 0

    report = run_scoring()
    print(format_report(report))

    if not args.no_archive:
        path = archive_report(report, identity, args.report_dir)
        print(f"Report archived to: {path}")

    all_passed = report["total_failed"] == 0 and report["total_tests"] > 0
    print("RESULT: PASS" if all_passed else "RESULT: FAIL")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
