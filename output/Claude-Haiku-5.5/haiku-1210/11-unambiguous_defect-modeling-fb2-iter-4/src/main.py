"""Command-line entry point for the Local Data Processing & Automated Testing Platform.

Usage examples:
    python src/main.py info
    python src/main.py test --verbose
    python src/main.py score --format json --output report.json
    python src/main.py run --employee-id E1001 --name "Alice"
    python src/main.py demo
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import unittest
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from scoring import FORMATS, TEST_FILE_PATTERN, ScoreReport, ScoringScript  # noqa: E402

PROJECT_ROOT = SRC_DIR.parent
DEFAULT_TESTS_DIR = PROJECT_ROOT / "tests"
DEFAULT_ARCHIVE_DIR = PROJECT_ROOT / "submissions"
PLATFORM_NAME = "Local Data Processing & Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"


@dataclass(frozen=True)
class Platform:
    name: str
    version: str
    python_version: str
    environment_path: str

    @classmethod
    def current(cls) -> "Platform":
        return cls(
            name=PLATFORM_NAME,
            version=PLATFORM_VERSION,
            python_version=sys.version.split()[0],
            environment_path=sys.prefix,
        )


@dataclass(frozen=True)
class UserIdentity:
    employee_id: str
    name: str = ""


def resolve_identity(employee_id: Optional[str], name: Optional[str]) -> Optional[UserIdentity]:
    """Build a UserIdentity from CLI arguments; None if no identity was given."""
    if employee_id is None or not employee_id.strip():
        if name and name.strip():
            raise ValueError("--name requires --employee-id")
        if employee_id is not None:
            raise ValueError("--employee-id must not be empty")
        return None
    return UserIdentity(employee_id=employee_id.strip(), name=(name or "").strip())


def archive_submission(identity: UserIdentity, report: ScoreReport, archive_dir: Path) -> Path:
    """Write a submission archive JSON file containing identity and score report."""
    archive_dir = Path(archive_dir)
    archive_dir.mkdir(parents=True, exist_ok=True)
    submission_id = uuid.uuid4().hex
    submitted_at = dt.datetime.now()
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", identity.employee_id)
    path = archive_dir / f"{safe_id}_{submitted_at:%Y%m%d%H%M%S}_{submission_id[:8]}.json"
    payload = {
        "submissionId": submission_id,
        "submittedAt": submitted_at.isoformat(timespec="seconds"),
        "archivePath": str(path),
        "identity": {"employeeId": identity.employee_id, "name": identity.name},
        "scoreReport": report.to_dict(),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def cmd_info(args: argparse.Namespace) -> int:
    platform_info = Platform.current()
    print(f"Name:            {platform_info.name}")
    print(f"Version:         {platform_info.version}")
    print(f"Python version:  {platform_info.python_version}")
    print(f"Environment:     {platform_info.environment_path}")
    print(f"Project root:    {PROJECT_ROOT}")
    print(f"Tests directory: {Path(args.tests_dir).resolve()}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    tests_dir = Path(args.tests_dir).resolve()
    if not tests_dir.is_dir():
        print(f"error: tests directory not found: {tests_dir}", file=sys.stderr)
        return 2
    suite = unittest.TestLoader().discover(
        start_dir=str(tests_dir),
        pattern=TEST_FILE_PATTERN,
        top_level_dir=str(tests_dir),
    )
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def _evaluate_and_report(args: argparse.Namespace) -> tuple:
    identity = resolve_identity(args.employee_id, args.name)
    script = ScoringScript()
    report = script.evaluate(args.tests_dir, args.format)
    output = report.render(args.format)
    if args.output:
        out_path = Path(args.output)
        if out_path.parent and not out_path.parent.exists():
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
        print(f"Report written to: {out_path.resolve()}")
    else:
        print(output)
    if identity is not None:
        archived = archive_submission(identity, report, Path(args.archive_dir))
        print(f"Submission archived: {archived}", file=sys.stderr)
    return report


def cmd_score(args: argparse.Namespace) -> int:
    _evaluate_and_report(args)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    report = _evaluate_and_report(args)
    if report.results and report.overall_pass_rate == 1.0:
        return 0
    return 1


def cmd_demo(args: argparse.Namespace) -> int:
    print("compare_numbers(3, 5)          ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)          ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)          ->", utils.compare_numbers(7, 5))
    data = [1, -2, 3, -4, 5]
    print("filter_data(data, x > 0)       ->", utils.filter_data(data, lambda x: x > 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)            ->", add10(5))
    print("extract_unique([3,1,3,2,1])    ->", utils.extract_unique([3, 1, 3, 2, 1]))
    nested = {"a": "TODO", "b": ["TODO", {"c": "TODO"}]}
    print("recursive_replace(nested)      ->", utils.recursive_replace(nested, "TODO", "DONE"))
    print("batch_map_replace(['cat','dog'])->",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    tests_args = argparse.ArgumentParser(add_help=False)
    tests_args.add_argument("--tests-dir", default=str(DEFAULT_TESTS_DIR),
                            help="directory containing unit tests (default: %(default)s)")

    identity_args = argparse.ArgumentParser(add_help=False)
    identity_args.add_argument("--employee-id", dest="employee_id", default=None,
                               help="employee ID used to identify the submission")
    identity_args.add_argument("--name", default=None, help="submitter name")
    identity_args.add_argument("--archive-dir", default=str(DEFAULT_ARCHIVE_DIR),
                               help="directory for submission archives (default: %(default)s)")

    report_args = argparse.ArgumentParser(add_help=False)
    report_args.add_argument("--format", choices=FORMATS, default="text",
                             help="report output format (default: %(default)s)")
    report_args.add_argument("--output", default=None, help="write report to this file")

    p_info = sub.add_parser("info", help="show platform information")
    p_info.add_argument("--tests-dir", default=str(DEFAULT_TESTS_DIR))
    p_info.set_defaults(handler=cmd_info)

    p_test = sub.add_parser("test", parents=[tests_args], help="run unit tests")
    p_test.add_argument("-v", "--verbose", action="store_true", help="verbose test output")
    p_test.set_defaults(handler=cmd_test)

    p_score = sub.add_parser("score", parents=[tests_args, report_args, identity_args],
                             help="run tests and generate score report")
    p_score.set_defaults(handler=cmd_score)

    p_run = sub.add_parser("run", parents=[tests_args, report_args, identity_args],
                           help="run tests, score, and archive submission; exit 0 only if all pass")
    p_run.set_defaults(handler=cmd_run)

    p_demo = sub.add_parser("demo", help="show examples of the data processing functions")
    p_demo.set_defaults(handler=cmd_demo)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
