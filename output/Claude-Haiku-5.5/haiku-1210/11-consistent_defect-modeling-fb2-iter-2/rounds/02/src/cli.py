"""Command-line interface for the data processing and testing platform.

Usage examples (run from the project root):

    python -m src
    python -m src --employee-id E1001 --name "Alice"
    python -m src --format json --output reports/alice.json
    python -m src --demo
"""

import argparse
import sys
from typing import List, Optional

from src import scoring
from src import utils


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run data processing functions' unit tests and produce a local score report.",
    )
    parser.add_argument("--employee-id", "-e", default="",
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", "-n", default="",
                        help="Name used to identify the submission.")
    parser.add_argument("--tests-dir", default=None,
                        help="Directory containing unit tests (default: <project>/tests).")
    parser.add_argument("--format", "-f", choices=["text", "json"], default="text",
                        help="Output format of the score report (default: text).")
    parser.add_argument("--output", "-o", default=None,
                        help="Optional file path to save the score report.")
    parser.add_argument("--demo", action="store_true",
                        help="Print a demonstration of the data processing functions and exit.")
    return parser


def run_demo(stream=None):
    """Print a short demonstration of every data processing function."""
    out = stream or sys.stdout
    out.write("compare_numbers(3, 5) = %r\n" % utils.compare_numbers(3, 5))
    out.write("filter_data([1, 2, 3, 4], lambda x: x %% 2 == 0) = %r\n"
              % utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    out.write("create_adder(10)(5) = %r\n" % add_ten(5))
    out.write("extract_unique([1, 2, 2, 3, 1, 4]) = %r\n"
              % utils.extract_unique([1, 2, 2, 3, 1, 4]))
    out.write("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) = %r\n"
              % utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    out.write("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) = %r\n"
              % utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))


def main(argv: Optional[List[str]] = None) -> int:
    """Entry point. Returns a process exit code (0 when all tests pass)."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        run_demo()
        return 0

    report, results = scoring.evaluate(
        tests_dir=args.tests_dir,
        employee_id=args.employee_id,
        name=args.name,
        output_format=args.format,
        output_path=args.output,
    )

    if args.format == "json":
        print(scoring.format_json(report))
    else:
        print(scoring.format_text(report))

    if args.output:
        print(f"Report saved to: {args.output}")

    return 0 if scoring.all_passed(results) else 1


if __name__ == "__main__":
    sys.exit(main())
