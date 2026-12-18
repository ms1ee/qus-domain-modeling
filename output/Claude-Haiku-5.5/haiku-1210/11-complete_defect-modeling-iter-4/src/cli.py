"""Command-line interface for the data processing and testing platform.

Usage examples:
    python -m src info
    python -m src demo
    python -m src test
    python -m src score --employee-id E1001 --name "Alice"
    python -m src all --employee-id E1001 --name "Alice"
"""

import argparse
import json
import os
import sys
from datetime import datetime

from . import PLATFORM_NAME, __version__
from . import scoring
from . import utils

MODULES = [
    ("utils", "Data processing module"),
]


def _runtime():
    return f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def _build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", default="", help="Employee ID of the submitter")
    common.add_argument("--name", default="", help="Name of the submitter")

    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", parents=[common], help="Show platform information")
    sub.add_parser("demo", parents=[common], help="Run demonstrations of all functions")
    sub.add_parser("test", parents=[common], help="Run all unit tests")
    sub.add_parser("score", parents=[common], help="Run tests and produce a score report")
    sub.add_parser("all", parents=[common], help="Run demo and score report")
    return parser


def _log_command(command_line, args):
    """Append the executed command with identity parameters to a JSON-lines log."""
    try:
        os.makedirs(scoring.REPORTS_DIR, exist_ok=True)
        entry = {
            "commandLine": command_line,
            "executedAt": datetime.now().isoformat(timespec="seconds"),
            "parameters": json.dumps(
                {
                    "command": args.command,
                    "employeeId": args.employee_id,
                    "name": args.name,
                },
                ensure_ascii=False,
            ),
        }
        with open(os.path.join(scoring.REPORTS_DIR, "command_log.jsonl"), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass  # Logging must never break command execution.


def _show_info():
    print(f"Platform : {PLATFORM_NAME}")
    print(f"Version  : {__version__}")
    print(f"Runtime  : {_runtime()}")
    print("Parameterized submission: supported (--employee-id, --name)")
    print("Modules:")
    for name, description in MODULES:
        print(f"  - {name}: {description}")
    return 0


def _run_demo():
    print("Numeric comparator")
    print("  compare_numbers(3, 5)  ->", utils.compare_numbers(3, 5))
    print("  compare_numbers(5, 5)  ->", utils.compare_numbers(5, 5))
    print("  compare_numbers(7, 5)  ->", utils.compare_numbers(7, 5))

    print("Conditional filter")
    print("  filter_data([1,2,3,4,5], even) ->", utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0))

    print("Dynamic adder generator")
    add_ten = utils.create_adder(10)
    print("  create_adder(10)(5) ->", add_ten(5))

    print("Unique list extractor")
    print("  extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))

    print("Recursive replacer")
    nested = {"a": [1, "x", {"b": "x"}], "c": ("x", 2)}
    print("  recursive_replace(nested, 'x', 'y') ->", utils.recursive_replace(nested, "x", "y"))

    print("Batch mapper & replacer")
    print(
        "  batch_map_replace(['cat','dog','fish'], {'cat':'kitty','dog':'puppy'}) ->",
        utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "kitty", "dog": "puppy"}),
    )
    return 0


def _run_score(args):
    report = scoring.run_scores(employee_id=args.employee_id, name=args.name)
    print(scoring.format_report(report))
    path = scoring.save_report(report)
    print(f"Report saved to: {path}")
    return 0 if report.total_tests > 0 and report.passed_tests == report.total_tests else 1


def main(argv=None):
    """Entry point. Returns the process exit code."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    args = parser.parse_args(raw_args)

    _log_command("python -m src " + " ".join(raw_args), args)

    if args.command == "info":
        return _show_info()
    if args.command == "demo":
        return _run_demo()
    if args.command == "test":
        return 0 if scoring.run_tests() else 1
    if args.command == "score":
        return _run_score(args)
    if args.command == "all":
        _run_demo()
        print()
        return _run_score(args)
    parser.error(f"unknown command: {args.command}")
    return 2
