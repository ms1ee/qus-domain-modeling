"""Command-line entry point of the platform.

Usage examples:
    python -m src                                   # run demo, tests and scoring
    python -m src test                              # run unit tests only
    python -m src score --employee-id E001 --name Alice
    python -m src --employee-id E001 --name Alice all
"""

from __future__ import annotations

import argparse
import datetime as _dt
import re
import sys
import unittest
from pathlib import Path
from typing import List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = PROJECT_ROOT / "tests"
REPORTS_DIR = PROJECT_ROOT / "reports"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import scoring  # noqa: E402
from src import utils  # noqa: E402
from src.app_info import COMMAND_NAME, get_platform  # noqa: E402

COMMANDS = ("all", "demo", "test", "score")


def run_demo() -> int:
    """Print examples of every data processing operation."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1,-2,3,-4], x>0)    ->", utils.filter_data([1, -2, 3, -4], lambda x: x > 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print(
        "recursive_replace(nested, 'x', 'y') ->",
        utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"),
    )
    print(
        "batch_map_replace(['cat','dog'], map) ->",
        utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}),
    )
    return 0


def run_unit_tests() -> int:
    """Run all unit tests in tests/ with verbose output."""
    print("== Unit tests ==")
    if not TESTS_DIR.is_dir():
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    suite = scoring.discover_tests(TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def _default_archive_path(employee_id: Optional[str], now: _dt.datetime) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", employee_id) if employee_id else "anonymous"
    return REPORTS_DIR / f"score_{safe_id}_{now.strftime('%Y%m%d_%H%M%S')}.json"


def run_score(employee_id: Optional[str], name: Optional[str], output: Optional[str]) -> int:
    """Run the scoring script, print the report and archive it as JSON."""
    print("== Scoring ==")
    now = _dt.datetime.now()
    report = scoring.build_report(employee_id=employee_id, user_name=name, now=now)
    print(scoring.format_report(report))
    path = Path(output) if output else _default_archive_path(employee_id, now)
    saved = scoring.write_report(report, path)
    print(f"Report saved to: {saved}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    platform = get_platform()
    parser = argparse.ArgumentParser(
        prog=COMMAND_NAME,
        description=f"{platform.name} v{platform.version}. {platform.description}",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name used to identify the submission.")
    parser.add_argument("--output", dest="output", default=None,
                        help="Path of the JSON score report (default: reports/ directory).")
    parser.add_argument("--version", action="version", version=platform.version)
    parser.add_argument("command", nargs="?", choices=COMMANDS, default="all",
                        help="all (default): demo + tests + score; demo; test; score.")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        return run_demo()
    if args.command == "test":
        return run_unit_tests()
    if args.command == "score":
        return run_score(args.employee_id, args.name, args.output)

    # "all": one-click execution of demo, tests and scoring.
    run_demo()
    print()
    test_code = run_unit_tests()
    print()
    run_score(args.employee_id, args.name, args.output)
    return test_code


if __name__ == "__main__":
    sys.exit(main())
