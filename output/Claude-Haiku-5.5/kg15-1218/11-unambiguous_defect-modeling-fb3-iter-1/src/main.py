"""Command-line entry point for the localized data processing and testing platform.

Examples:
    python src/main.py
    python src/main.py --employee-id E1001 --name "Alice" --format json --output report.json
    python src/main.py --demo --no-tests
"""

import argparse
import datetime as dt
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from scoring import Submission, format_json, format_text, run_scoring  # noqa: E402

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"


def _non_empty(value, label):
    """Validate that a command-line value is a non-empty string."""
    if value is None or not str(value).strip():
        raise argparse.ArgumentTypeError(f"{label} must be a non-empty string")
    return str(value).strip()


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python src/main.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: run data operations demos, "
                    "unit tests and local scoring.",
    )
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    parser.add_argument("--employee-id", dest="employee_id", type=lambda v: _non_empty(v, "employee-id"),
                        default=None, help="Employee ID used to identify the submission")
    parser.add_argument("--name", dest="name", type=lambda v: _non_empty(v, "name"),
                        default=None, help="Name of the submitter")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="Output format of the score report (default: text)")
    parser.add_argument("--tests-dir", dest="tests_dir",
                        default=os.path.join(PROJECT_ROOT, "tests"),
                        help="Directory containing unit tests (default: ./tests)")
    parser.add_argument("--output", dest="output", default=None,
                        help="Optional file path to archive the score report")
    parser.add_argument("--demo", action="store_true",
                        help="Run example executions of every data processing operation")
    parser.add_argument("--no-tests", dest="no_tests", action="store_true",
                        help="Skip unit tests and scoring")
    return parser


def run_demo():
    """Print examples of every data processing operation."""
    print("Demo of data processing operations")
    print("-" * 40)
    print("compare_numbers(3, 7)            ->", utils.compare_numbers(3, 7))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(9.5, 2)          ->", utils.compare_numbers(9.5, 2))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add_ten(5))
    print("extract_unique([1,2,1,3,2])      ->", utils.extract_unique([1, 2, 1, 3, 2]))
    print("recursive_replace(nested, 'x', 'y'):")
    print("  ->", utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map):")
    print("  ->", utils.batch_map_replace(["cat", "dog", "bird"],
                                          {"cat": "feline", "dog": "canine"}))
    print("-" * 40)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if (args.employee_id is None) != (args.name is None):
        parser.error("--employee-id and --name must be provided together")

    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Run at: {dt.datetime.now().isoformat(timespec='seconds')}")

    if args.demo:
        run_demo()

    if args.no_tests:
        return 0

    submission = None
    if args.employee_id is not None and args.name is not None:
        submission = Submission(employee_id=args.employee_id, name=args.name)

    try:
        report, results = run_scoring(args.tests_dir, output_format=args.output_format,
                                      submission=submission)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    rendered = format_json(report) if args.output_format == "json" else format_text(report, results)
    print(rendered)

    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(out_dir, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(format_json(report) if args.output_format == "json" else rendered)
        print(f"Report archived to: {args.output}")

    all_passed = bool(results) and all(item.passed for item in results)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
