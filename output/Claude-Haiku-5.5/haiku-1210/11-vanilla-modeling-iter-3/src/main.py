"""Command-line entry point for the localized data processing platform.

Examples:
    python src/main.py                                  # run demo, tests and scoring
    python src/main.py --mode test                      # only unit tests
    python src/main.py --mode score --employee-id E001 --name "Alice"
"""

import argparse
import datetime
import json
import os
import sys
import unittest
import uuid

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SRC_DIR, os.pardir))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import REPORTS_DIR, TESTS_DIR, ensure_paths, run_scoring  # noqa: E402

PLATFORM_NAME = "Localized Data Processing & Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
MODES = ("all", "demo", "test", "score")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}",
    )
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="all",
        help="all: demo + tests + scoring (default); demo; test; score",
    )
    parser.add_argument("--version", action="version", version=PLATFORM_VERSION)
    return parser


def record_submission(employee_id, name, mode, reports_dir=REPORTS_DIR):
    """Append a submission record (identity + timestamp) to reports/submissions.json."""
    os.makedirs(reports_dir, exist_ok=True)
    path = os.path.join(reports_dir, "submissions.json")
    records = []
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
                if isinstance(loaded, list):
                    records = loaded
        except (OSError, json.JSONDecodeError):
            records = []
    record = {
        "submissionId": uuid.uuid4().hex,
        "submittedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "employeeId": employee_id,
        "name": name,
        "mode": mode,
    }
    records.append(record)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(records, fh, indent=2, ensure_ascii=False)
    return record


def run_demo():
    """Print examples of every data processing operation."""
    print("--- Data processing demo ---")
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        =", utils.compare_numbers(7, 5))
    print("filter_data([1..10], even)   =", utils.filter_data(range(1, 11), lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)          =", add_ten(5))
    print("extract_unique([3,1,3,2,1])  =", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": [1, {"b": 2}], "c": (2, 3)}
    print("recursive_replace(nested,2,9)=", utils.recursive_replace(nested, 2, 9))
    print(
        "batch_map_replace(['x','y'], {'x':'X'}) =",
        utils.batch_map_replace(["x", "y"], {"x": "X"}),
    )
    print("--- End of demo ---")


def run_tests():
    """Run all unit tests in the tests/ directory. Returns True on success."""
    ensure_paths()
    if not os.path.isdir(TESTS_DIR):
        print(f"Tests directory not found: {TESTS_DIR}")
        return False
    suite = unittest.defaultTestLoader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def main(argv=None):
    args = build_parser().parse_args(argv)
    employee_id = args.employee_id
    name = args.name

    record = record_submission(employee_id, name, args.mode)
    print(f"Submission {record['submissionId']} recorded at {record['submittedAt']}")
    if employee_id or name:
        print(f"Submitter: employeeId={employee_id or '-'} name={name or '-'}")

    success = True
    if args.mode in ("all", "demo"):
        run_demo()
    if args.mode in ("all", "test"):
        success = run_tests() and success
    if args.mode in ("all", "score"):
        run_scoring(employee_id=employee_id, name=name)

    print("RESULT:", "SUCCESS" if success else "FAILURE")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
