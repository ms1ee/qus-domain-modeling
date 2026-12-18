"""Command-line interface for the platform.

Usage (from the project root):
    python -m src [--employee-id ID] [--name NAME] [--archive-dir DIR] [--format text|json] COMMAND

Commands:
    demo   Run every data processing function on sample inputs
    test   Run all unit tests in tests/
    score  Compute local scores, print them and archive the submission
    all    demo + test + score in one run
"""

import argparse
import json
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import scoring
from . import utils

DEFAULT_ARCHIVE_DIR = scoring.PROJECT_ROOT / "submissions"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name used to identify the submission.")
    parser.add_argument("--archive-dir", dest="archive_dir", default=None,
                        help="Directory where submissions are archived (default: submissions/).")
    parser.add_argument("--format", dest="format", choices=scoring.SUPPORTED_FORMATS, default="text",
                        help="Output format for score reports (default: text).")

    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    sub.add_parser("demo", help="Run all processing functions on sample data.")
    sub.add_parser("test", help="Run all unit tests.")
    sub.add_parser("score", help="Compute and archive local scores.")
    sub.add_parser("all", help="Run demo, tests and scoring.")
    return parser


def run_demo() -> None:
    """Exercise every processing function and print the results."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))

    numbers = [1, 15, 8, 22, 4]
    print("filter_data(numbers, x > 5) =", utils.filter_data(numbers, lambda x: x > 5))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    config = {"host": "{env}", "nested": ["{env}", {"env": "{env}"}]}
    print("recursive_replace(config, '{env}', 'prod') =",
          utils.recursive_replace(config, "{env}", "prod"))

    labels = {"status": ["A", "B"], "code": "A"}
    print("batch_map_replace(labels, {'A': 'Active', 'B': 'Blocked'}) =",
          utils.batch_map_replace(labels, {"A": "Active", "B": "Blocked"}))


def run_tests(tests_dir: Optional[Path] = None) -> bool:
    """Discover and run all unit tests. Returns True if all passed."""
    scoring.ensure_import_paths()
    directory = Path(tests_dir) if tests_dir is not None else scoring.TESTS_DIR
    if not directory.is_dir():
        print(f"No tests directory found at {directory}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(directory), pattern="test_*.py",
                            top_level_dir=str(directory))
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def _safe_tag(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"[^A-Za-z0-9_-]", "_", value.strip())


def archive_submission(report: scoring.ScoreReport, command: str,
                       employee_id: Optional[str], name: Optional[str],
                       archive_dir: Path) -> Path:
    """Write the submission (identity + score report) into a timestamped folder."""
    now = datetime.now()
    tag = _safe_tag(employee_id) or _safe_tag(name) or "anonymous"
    folder = archive_dir / f"{now:%Y%m%d_%H%M%S}_{tag}"
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "submittedAt": now.isoformat(timespec="seconds"),
        "command": command,
        "userIdentity": {"employeeId": employee_id, "name": name},
        "archivePath": str(folder),
        "scoreReport": report.to_dict(),
    }
    (folder / "submission.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "score_report.txt").write_text(
        scoring.format_report(report, "text") + "\n", encoding="utf-8")
    return folder


def _archive_dir(args) -> Path:
    return Path(args.archive_dir) if args.archive_dir else DEFAULT_ARCHIVE_DIR


def _score_and_archive(args, command: str) -> int:
    report = scoring.run_scoring(output_format=args.format)
    print(scoring.format_report(report, args.format))
    folder = archive_submission(report, command, args.employee_id, args.name, _archive_dir(args))
    print(f"Submission archived to: {folder}")
    return 0


def cmd_demo(args) -> int:
    run_demo()
    return 0


def cmd_test(args) -> int:
    return 0 if run_tests() else 1


def cmd_score(args) -> int:
    return _score_and_archive(args, "score")


def cmd_all(args) -> int:
    run_demo()
    print()
    tests_ok = run_tests()
    print()
    score_code = _score_and_archive(args, "all")
    return 0 if (tests_ok and score_code == 0) else 1


HANDLERS = {
    "demo": cmd_demo,
    "test": cmd_test,
    "score": cmd_score,
    "all": cmd_all,
}


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.employee_id is not None and not args.employee_id.strip():
        parser.error("--employee-id must not be empty")
    if args.name is not None and not args.name.strip():
        parser.error("--name must not be empty")
    return HANDLERS[args.command](args)
