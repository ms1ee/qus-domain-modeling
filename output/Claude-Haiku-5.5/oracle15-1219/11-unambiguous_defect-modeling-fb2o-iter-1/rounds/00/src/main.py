"""Command-line entry point for the data processing and testing platform.

Examples:
    python -m src.main
    python -m src.main --employee-id E1001 --name "Alice" --format json
    python -m src.main --demo --no-save
    python -m src.main --list-functions

Exit status: 0 if the total score is 100 (all tests passed), otherwise 1.
"""

import argparse
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import PLATFORM_NAME, PLATFORM_VERSION  # noqa: E402
from src import scoring  # noqa: E402
from src import utils  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dpt",
        description=(
            f"{PLATFORM_NAME} - run data processing functions, unit tests "
            "and local score feedback in one command."
        ),
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID used to identify the submission")
    parser.add_argument("--name", default=None,
                        help="user name used to identify the submission")
    parser.add_argument("--format", choices=scoring.SUPPORTED_FORMATS,
                        default="text", help="output format (default: text)")
    parser.add_argument("--output-dir", dest="output_dir",
                        default=scoring.DEFAULT_REPORT_DIR,
                        help="directory where the report is saved")
    parser.add_argument("--no-save", dest="no_save", action="store_true",
                        help="do not save the report to disk")
    parser.add_argument("--demo", action="store_true",
                        help="print sample results of every processing function")
    parser.add_argument("--list-functions", dest="list_functions",
                        action="store_true",
                        help="list the processing functions and exit")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    return parser


def list_functions_lines() -> list[str]:
    lines = [f"{'Function':<22}{'Module':<30}Covered by"]
    for spec in scoring.MODULE_SPECS:
        lines.append(f"{spec.function_name:<22}{spec.display_name:<30}"
                     f"tests/{spec.test_module}.py")
    return lines


def demo_lines() -> list[str]:
    """Run every processing function on small sample data and describe results."""
    add_five = utils.create_adder(5)
    nested = {"greeting": "hello", "items": ["hello", ("x", "hello")]}
    mapping = {1: 10, 2: 20}
    return [
        f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}",
        f"filter_data([1, 2, 3, 4], even) = "
        f"{utils.filter_data([1, 2, 3, 4], lambda v: v % 2 == 0)}",
        f"create_adder(5)(10) = {add_five(10)}",
        f"extract_unique([3, 1, 3, 2, 1]) = {utils.extract_unique([3, 1, 3, 2, 1])}",
        "recursive_replace(nested, 'hello', 'bye') = "
        f"{utils.recursive_replace(nested, 'hello', 'bye')}",
        f"batch_map_replace([1, 2, 3], {mapping}) = "
        f"{utils.batch_map_replace([1, 2, 3], mapping)}",
    ]


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_functions:
        print("\n".join(list_functions_lines()))
        return 0

    if args.demo:
        print("Demo results")
        print("============")
        print("\n".join(demo_lines()))
        print()

    report = scoring.generate_report(
        employee_id=args.employee_id,
        name=args.name,
        output_format=args.format,
    )
    print(report.render(args.format))

    if not args.no_save:
        path = scoring.save_report(report, args.output_dir)
        print(f"\nReport saved to: {path}")

    return 0 if report.total_score >= scoring.FULL_SCORE else 1


if __name__ == "__main__":
    sys.exit(main())
