"""Command-line interface for the platform.

Examples:
    python -m src
    python -m src --user-id E1001 --name "Alice" --format json
    python -m src --info
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone

from . import PLATFORM_NAME, __version__
from .models import Submission, User
from .scoring import PROJECT_ROOT, TESTS_DIR, build_scoring_report, render_text, run_tests

COMMAND_NAME = "python -m src"
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")
DEFAULT_USER_ID = "unknown"
DEFAULT_USER_NAME = "unknown"


def build_parser():
    parser = argparse.ArgumentParser(
        prog=COMMAND_NAME,
        description="Run all data processing functions and tests, then print and archive scores.",
    )
    parser.add_argument("--version", action="version", version=f"{PLATFORM_NAME} {__version__}")
    parser.add_argument("--info", action="store_true", help="show platform information and exit")
    parser.add_argument("--user-id", default=None, help="employee ID of the submitter")
    parser.add_argument("--name", default=None, help="name of the submitter")
    parser.add_argument(
        "--format", choices=["text", "json"], default="text", help="output format (default: text)"
    )
    parser.add_argument(
        "--tests-dir", default=TESTS_DIR, help="directory containing unit tests (default: tests/)"
    )
    parser.add_argument(
        "--report-dir", default=DEFAULT_REPORT_DIR, help="directory for archived JSON reports"
    )
    parser.add_argument("--no-archive", action="store_true", help="do not archive the report to disk")
    parser.add_argument("-v", "--verbose", action="store_true", help="print a short run summary")
    return parser


def _print_info():
    print(f"Platform : {PLATFORM_NAME}")
    print(f"Version  : {__version__}")
    print(f"Command  : {COMMAND_NAME}")
    print("Modules  : utils (compare_numbers, filter_data, create_adder, "
          "extract_unique, recursive_replace, batch_map_replace)")


def _archive(report, report_dir, submission_id):
    os.makedirs(report_dir, exist_ok=True)
    path = os.path.join(report_dir, f"{submission_id}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2, ensure_ascii=False)
    return path


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.info:
        _print_info()
        return 0

    submission = Submission(
        submission_id=uuid.uuid4().hex,
        timestamp=datetime.now(timezone.utc),
        status="completed",
        user=User(
            employee_id=args.user_id if args.user_id else DEFAULT_USER_ID,
            name=args.name if args.name else DEFAULT_USER_NAME,
        ),
    )

    try:
        result = run_tests(tests_dir=args.tests_dir, verbosity=1 if args.verbose else 0)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - defensive
        print(f"error: test run failed: {exc}", file=sys.stderr)
        return 2

    report = build_scoring_report(result, submission=submission, output_format=args.format)

    if args.format == "json":
        output = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    else:
        output = render_text(report, platform_label=f"{PLATFORM_NAME} v{__version__}")
    print(output)

    if not args.no_archive:
        try:
            path = _archive(report, args.report_dir, submission.submission_id)
            if args.format == "text":
                print(f"\nReport archived to: {path}")
        except OSError as exc:
            print(f"warning: could not archive report: {exc}", file=sys.stderr)

    all_passed = report.failed == 0 and report.passed > 0
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
