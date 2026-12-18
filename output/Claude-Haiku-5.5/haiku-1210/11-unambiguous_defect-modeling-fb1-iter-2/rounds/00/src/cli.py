"""Command-line interface of the Data Processing & Automated Testing Platform.

Examples:
    python src/cli.py info
    python src/cli.py test -v
    python src/cli.py score --employee-id E1001 --name "Alice"
    python src/cli.py run --employee-id E1001 --name "Alice" --json
"""

import argparse
import sys
import unittest
from pathlib import Path
from typing import List, Optional

import scoring

PLATFORM_NAME = "Localized Data Processing & Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PLATFORM_DESCRIPTION = (
    "Local platform for common data processing operations and automated "
    "unit-test based quality scoring, operated entirely from the command line."
)
MODULES = {
    "utils": "Data processing module: compare_numbers, filter_data, create_adder, "
             "extract_unique, recursive_replace, batch_map_replace",
}
COMMANDS = {
    "info": "Show platform information and available modules",
    "test": "Run all unit tests",
    "score": "Run tests and produce a score report",
    "run": "Run tests and produce a score report (exit code reflects test result)",
}


def _add_identity_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", default="", help="Employee ID of the submitter")
    parser.add_argument("--name", default="", help="Name of the submitter")


def _add_score_args(parser: argparse.ArgumentParser) -> None:
    _add_identity_args(parser)
    parser.add_argument("--json", action="store_true", help="Print the report as JSON")
    parser.add_argument("--no-save", action="store_true", help="Do not archive the report")
    parser.add_argument(
        "--output-dir",
        default=None,
        help=f"Directory for archived reports (default: {scoring.REPORTS_DIR})",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}. {PLATFORM_DESCRIPTION}",
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    sub.add_parser("info", help=COMMANDS["info"])

    p_test = sub.add_parser("test", help=COMMANDS["test"])
    p_test.add_argument("-v", "--verbose", action="store_true", help="Verbose test output")

    p_score = sub.add_parser("score", help=COMMANDS["score"])
    _add_score_args(p_score)

    p_run = sub.add_parser("run", help=COMMANDS["run"])
    p_run.add_argument("-v", "--verbose", action="store_true", help="Verbose test output")
    _add_score_args(p_run)

    return parser


def _cmd_info(args: argparse.Namespace) -> int:
    print(f"Name       : {PLATFORM_NAME}")
    print(f"Version    : {PLATFORM_VERSION}")
    print(f"Description: {PLATFORM_DESCRIPTION}")
    print("Modules:")
    for name, desc in MODULES.items():
        print(f"  - {name}: {desc}")
    print("Commands:")
    for name, desc in COMMANDS.items():
        print(f"  - {name}: {desc}")
    return 0


def _cmd_test(args: argparse.Namespace) -> int:
    suite = scoring.discover_tests()
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1, stream=sys.stdout)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def _score(args: argparse.Namespace, raw_argv: List[str]) -> scoring.ScoreReport:
    report = scoring.build_report(
        employee_id=args.employee_id,
        user_name=args.name,
        command_parameters=raw_argv,
    )
    if args.json:
        print(scoring.report_to_json(report))
    else:
        print(scoring.format_report(report))
    if not args.no_save:
        reports_dir = Path(args.output_dir) if args.output_dir else scoring.REPORTS_DIR
        path = scoring.save_report(report, reports_dir)
        print(f"Report archived to: {path}")
    return report


def _cmd_score(args: argparse.Namespace) -> int:
    _score(args, args.raw_argv)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    suite = scoring.discover_tests()
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1, stream=sys.stdout)
    result = runner.run(suite)
    report = _score(args, args.raw_argv)
    if not result.wasSuccessful():
        return 1
    return 0 if report.passed_tests == report.total_tests else 1


_HANDLERS = {
    "info": _cmd_info,
    "test": _cmd_test,
    "score": _cmd_score,
    "run": _cmd_run,
}


def main(argv: Optional[List[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    args.raw_argv = raw_argv
    handler = _HANDLERS[args.command]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
