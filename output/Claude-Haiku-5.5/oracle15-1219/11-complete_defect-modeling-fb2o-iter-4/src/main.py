"""Command-line entry point for the local data processing platform.

Usage examples:
    python src/main.py info
    python src/main.py --employee-id E001 --name Alice run
    python src/main.py --employee-id E001 --name Alice test
    python src/main.py --employee-id E001 --name Alice score --format json --output reports/score.json
"""

import argparse
import datetime
import io
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import PLATFORM_NAME, PLATFORM_VERSION, TESTS_DIR, PROCESSING_FUNCTIONS  # noqa: E402
from models import CommandLineExecution, Platform, User  # noqa: E402
from scoring import run_scoring  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def _print_header(user, command, argv):
    execution = CommandLineExecution(
        command=command,
        arguments=" ".join(argv),
        timestamp=datetime.datetime.now(),
    )
    print(f"[{execution.timestamp.isoformat(timespec='seconds')}] "
          f"command={execution.command} user={user.name or '-'} "
          f"employeeId={user.employee_id or '-'}")


def cmd_info(args, user):
    platform = Platform(PLATFORM_NAME, PLATFORM_VERSION)
    print(f"Platform: {platform.name} v{platform.version}")
    print("Processing functions:")
    for name, category, description in PROCESSING_FUNCTIONS:
        print(f"  - {name} [{category}]: {description}")
    return 0


def cmd_run(args, user):
    print("Running demonstration of all processing functions:")
    results = [
        ("compare_numbers(3, 7)", compare_numbers(3, 7)),
        ("filter_data([1, 2, 3, 4], even)",
         filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)),
        ("create_adder(5)(10)", create_adder(5)(10)),
        ("extract_unique([3, 1, 3, 2, 1])", extract_unique([3, 1, 3, 2, 1])),
        ("recursive_replace({'a': [1, {'b': 1}]}, 1, 'one')",
         recursive_replace({"a": [1, {"b": 1}]}, 1, "one")),
        ("batch_map_replace(['cat', 'dog'], {...})",
         batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"})),
    ]
    for label, value in results:
        print(f"  {label} -> {value!r}")
    return 0


def cmd_test(args, user):
    if not os.path.isdir(TESTS_DIR):
        print(f"Tests directory not found: {TESTS_DIR}", file=sys.stderr)
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
    result = runner.run(suite)
    print(f"Tests run: {result.testsRun}, failures: {len(result.failures)}, "
          f"errors: {len(result.errors)}, skipped: {len(result.skipped)}")
    return 0 if result.wasSuccessful() else 1


def cmd_score(args, user):
    report = run_scoring(
        user=user,
        output_format=args.format,
        output_path=args.output,
        tests_dir=TESTS_DIR,
    )
    content = report.to_json() if args.format == "json" else report.to_text()
    print(content)
    if args.output:
        print(f"Report written to: {args.output}")
    return 0


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", default="", help="Employee ID of the submitter")
    common.add_argument("--name", default="", help="Name of the submitter")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Local data processing and automated testing platform.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("info", parents=[common], help="Show platform information")
    sub.add_parser("run", parents=[common], help="Execute all processing functions (demo)")
    sub.add_parser("test", parents=[common], help="Run all unit tests")

    score = sub.add_parser("score", parents=[common], help="Run local scoring")
    score.add_argument("--format", choices=["text", "json"], default="text",
                       help="Report format (default: text)")
    score.add_argument("--output", default=None, help="Optional file path to write the report")

    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    user = User(employee_id=args.employee_id, name=args.name)

    handlers = {
        "info": cmd_info,
        "run": cmd_run,
        "test": cmd_test,
        "score": cmd_score,
    }
    _print_header(user, args.command, argv)
    try:
        return handlers[args.command](args, user)
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
