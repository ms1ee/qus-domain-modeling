"""Command-line entry point.

Examples:
    python src/main.py
    python src/main.py --user-id E1001 --name "Alice"
    python src/main.py --user-id E1001 --skip-demo --report-dir ./reports
"""

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from scoring import format_report, run_scoring  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo() -> None:
    """Execute every data processing function on sample data and print results."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)      ->", compare_numbers(3, 5))
    print("compare_numbers(5, 5)      ->", compare_numbers(5, 5))
    print("compare_numbers(7, 5)      ->", compare_numbers(7, 5))

    values = [1, -2, 3, -4, 5]
    print("filter_data(positives)     ->", filter_data(values, lambda x: x > 0))

    add_ten = create_adder(10)
    print("create_adder(10)(5)        ->", add_ten(5))

    print("extract_unique(...)        ->", extract_unique(["a", "b", "a", "c", "b"]))

    template = {"host": "$HOST", "ports": ["$PORT", 8080], "nested": {"user": "$HOST"}}
    print("recursive_replace(...)     ->",
          recursive_replace(template, "$HOST", "localhost"))

    print("batch_map_replace(list)    ->",
          batch_map_replace(["red", "blue", "green"], {"red": "R", "blue": "B"}))
    print("batch_map_replace(dict)    ->",
          batch_map_replace({"code": "US", "lang": "FR"}, {"US": "United States"}))
    print("batch_map_replace(value)   ->", batch_map_replace("x", {"x": "y"}))
    print()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--user-id", "--employee-id", dest="user_id", default=None,
                        help="Employee ID or user identifier used to label the report.")
    parser.add_argument("--name", default=None, help="Name of the submitter.")
    parser.add_argument("--report-dir", default=None,
                        help="Directory where JSON reports are archived (default: ./reports).")
    parser.add_argument("--skip-demo", action="store_true",
                        help="Skip the function demonstration and only run tests and scoring.")
    args = parser.parse_args(argv)

    user_id = args.user_id or None
    name = args.name or None

    if user_id or name:
        print(f"Submitter: {user_id or '-'} / {name or '-'}")
        print()

    if not args.skip_demo:
        run_demo()

    report = run_scoring(
        user_id=user_id,
        name=name,
        report_dir=Path(args.report_dir) if args.report_dir else None,
        write=True,
    )
    print(format_report(report))
    print(f"Report archived to: {report.get('report_path')}")

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
