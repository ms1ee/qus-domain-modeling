"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py --user-id E1001 --name Alice all
    python src/main.py demo
    python src/main.py test
    python src/main.py --user-id E1001 score
"""

import argparse
import datetime
import json
import re
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplat",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", default=None, help="employee ID used to mark results")
    parser.add_argument("--name", default=None, help="user name used to mark results")
    parser.add_argument(
        "--report-dir",
        default=str(ROOT_DIR / "reports"),
        help="directory where score reports are archived as JSON",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("all", help="run demo, unit tests and scoring (default)")
    sub.add_parser("demo", help="run example calls of all data processing functions")
    sub.add_parser("test", help="run all unit tests in tests/")
    sub.add_parser("score", help="run tests, output module scores and archive report")
    return parser


def run_demo():
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)        ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)          ->", add5(10))
    print("extract_unique([3,1,3,2,1])  ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 2}], "c": 2}
    print("recursive_replace(nested, 2, 99) ->", utils.recursive_replace(nested, 2, 99))
    print("batch_map_replace(['x','y'], {'x':'X'}) ->",
          utils.batch_map_replace(["x", "y"], {"x": "X"}))
    return 0


def run_tests():
    scoring.ensure_paths()
    loader = unittest.TestLoader()
    if not scoring.TESTS_DIR.is_dir():
        print("No tests directory found:", scoring.TESTS_DIR)
        return 1
    suite = loader.discover(start_dir=str(scoring.TESTS_DIR), top_level_dir=str(scoring.TESTS_DIR))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def _identity(args):
    return {
        "user_id": args.user_id,
        "name": args.name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
    }


def run_score(args):
    result = scoring.evaluate()
    print(scoring.format_report(result))
    identity = _identity(args)
    report = {"identity": identity, "result": result}
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", args.user_id or "anonymous")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = report_dir / f"report_{safe_id}_{stamp}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print()
    print(f"User: {args.user_id or 'anonymous'} {args.name or ''}".rstrip())
    print(f"Report archived to: {path}")
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "demo":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(args)

    # command == "all"
    run_demo()
    print()
    test_code = run_tests()
    print()
    run_score(args)
    return test_code


if __name__ == "__main__":
    sys.exit(main())
