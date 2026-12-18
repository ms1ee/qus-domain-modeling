"""Command-line interface for the data processing and testing platform.

Usage examples:
    python -m src.cli                                  # run demo, score, archive
    python -m src.cli --employee-id E001 --name Alice  # with identity marking
    python -m src.cli test                             # verbose unit tests only
    python -m src.cli score                            # scoring only
    python -m src.cli demo                             # demonstrate functions
"""

import argparse
import json
import sys
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from . import utils
from .scoring import (
    PROJECT_ROOT,
    TESTS_DIR,
    ScoringScript,
    ensure_import_paths,
    format_report,
)

DEFAULT_ARCHIVE_DIR = PROJECT_ROOT / "archive"


def run_demo() -> None:
    """Exercise every utility function with sample data and print the results."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2.5, 2.5) =", utils.compare_numbers(2.5, 2.5))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("\n== Conditional Filter ==")
    values = [1, -2, 3, -4, 5]
    print("filter_data(values, x > 0) =", utils.filter_data(values, lambda x: x > 0))

    print("\n== Dynamic Adder Generator ==")
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("\n== Unique List Extractor ==")
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("\n== Recursive Replacer ==")
    nested = {"a": [1, "x", {"b": "x"}], "c": ("x", 2)}
    print("recursive_replace(nested, 'x', 'y') =", utils.recursive_replace(nested, "x", "y"))

    print("\n== Batch Mapper & Replacer ==")
    labels = ["red", "green", "blue", "red"]
    print(
        "batch_map_replace(labels, {'red': 'R', 'green': 'G'}) =",
        utils.batch_map_replace(labels, {"red": "R", "green": "G"}),
    )


def run_unit_tests(verbosity: int = 2) -> Optional[unittest.TestResult]:
    """Run all unit tests in tests/ verbosely. Returns None if the tests directory is missing."""
    if not TESTS_DIR.is_dir():
        print(f"Tests directory not found: {TESTS_DIR}")
        return None
    ensure_import_paths()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern="test_*.py",
        top_level_dir=str(TESTS_DIR),
    )
    runner = unittest.TextTestRunner(verbosity=verbosity)
    return runner.run(suite)


def archive_submission(
    report_dict: dict,
    archive_dir: Path,
    employee_id: Optional[str],
    name: Optional[str],
) -> dict:
    """Write a submission record (identity + score report) to the archive directory."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    submitted_at = datetime.now().isoformat(timespec="seconds")
    archive_id = f"{(employee_id or 'anonymous')}-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"
    record = {
        "archiveId": archive_id,
        "submittedAt": submitted_at,
        "userIdentity": {"employeeId": employee_id, "name": name},
        "scoreReport": report_dict,
    }
    path = archive_dir / f"{archive_id}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID used to mark the submission.")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name used to mark the submission.")
    parser.add_argument("--archive-dir", dest="archive_dir", default=str(DEFAULT_ARCHIVE_DIR),
                        help="Directory where submission records are archived.")
    parser.add_argument("--no-archive", dest="no_archive", action="store_true",
                        help="Do not write an archive record.")

    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("all", help="Run demo, scoring and archive (default).")
    subparsers.add_parser("demo", help="Demonstrate all processing functions.")
    subparsers.add_parser("test", help="Run unit tests verbosely.")
    subparsers.add_parser("score", help="Run scoring script and print report.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    archive_dir = Path(args.archive_dir)

    if command == "demo":
        run_demo()
        return 0

    if command == "test":
        result = run_unit_tests(verbosity=2)
        if result is None:
            return 1
        return 0 if result.wasSuccessful() else 1

    if command == "score":
        report = ScoringScript().run()
        print(format_report(report))
        return 0 if report.total_score == 100.0 else 1

    # command == "all"
    run_demo()
    print()
    report = ScoringScript().run()
    print(format_report(report))
    if not args.no_archive:
        record = archive_submission(
            report.to_dict(), archive_dir, args.employee_id, args.name
        )
        print(f"\nSubmission archived: {record['archiveId']}")
    if args.employee_id or args.name:
        print(f"Submitted by: {args.name or '-'} (employee ID: {args.employee_id or '-'})")
    return 0 if report.total_score == 100.0 else 1


if __name__ == "__main__":
    sys.exit(main())
