"""Command-line entry point.

Examples:
    python src/main.py --user-id E1001 --user-name "Alice"
    python src/main.py --demo --user-id E1001 --user-name "Alice" --no-archive
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.scoring import REPORTS_DIR, format_report, run_scoring  # noqa: E402
from src.utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform (CLI)."
    )
    parser.add_argument("--user-id", default="anonymous", help="Employee ID or other identifier.")
    parser.add_argument("--user-name", default="anonymous", help="User name for result archiving.")
    parser.add_argument("--demo", action="store_true", help="Print demonstrations of every utility function.")
    parser.add_argument("--no-archive", action="store_true", help="Do not write the JSON report to disk.")
    parser.add_argument(
        "--report-dir",
        default=None,
        help=f"Directory for archived reports (default: {REPORTS_DIR}).",
    )
    return parser


def run_demo() -> None:
    print("Demo of utility functions")
    print("-" * 40)
    print("compare_numbers(1, 2)        =", compare_numbers(1, 2))
    print("compare_numbers(2, 2)        =", compare_numbers(2, 2))
    print("compare_numbers(3, 2)        =", compare_numbers(3, 2))
    print("filter_data([1,2,3,4], even) =", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(5)(10)          =", create_adder(5)(10))
    print("extract_unique([1,2,2,3,1,4]) =", extract_unique([1, 2, 2, 3, 1, 4]))
    print(
        "recursive_replace(nested)    =",
        recursive_replace({"a": [1, {"b": 1}], "c": 2}, 1, 100),
    )
    print(
        "batch_map_replace(list)      =",
        batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}),
    )
    print("-" * 40)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if args.demo:
        run_demo()

    report_dir = Path(args.report_dir) if args.report_dir else None
    report = run_scoring(
        user_id=args.user_id,
        user_name=args.user_name,
        archive=not args.no_archive,
        reports_dir=report_dir,
    )
    print(format_report(report))

    all_passed = report["total_tests"] > 0 and report["total_passed"] == report["total_tests"]
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
