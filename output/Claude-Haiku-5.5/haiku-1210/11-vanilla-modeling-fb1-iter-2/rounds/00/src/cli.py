"""Command-line interface for the data processing platform.

Commands:
    demo   Run example calls of every data processing function.
    test   Run all unit tests in tests/.
    score  Run tests, compute scores and save a JSON report.
    all    Run demo, tests and scoring in sequence (default).
"""

import argparse
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402
from __init__ import PLATFORM_NAME, PLATFORM_VERSION  # noqa: E402


def _print_header(title):
    print("=" * 72)
    print(title)
    print("=" * 72)


def run_demo():
    """Print an example result for each data processing function."""
    _print_header(f"{PLATFORM_NAME} v{PLATFORM_VERSION} - Demo")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add10(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'a', 'z') ->",
          utils.recursive_replace({"k": ["a", {"x": "a"}], "n": "b"}, "a", "z"))
    print("batch_map_replace(['cat','dog'], map) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests(verbosity=2):
    """Discover and run all tests in the tests/ directory."""
    tests_dir = scoring.TESTS_DIR
    _print_header("Unit Tests")
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(employee_id, name, output_dir, save=True):
    """Compute scores, print the report and optionally save it."""
    _print_header("Scoring")
    report = scoring.run_scoring(
        employee_id=employee_id,
        name=name,
        output_dir=output_dir,
        save=save,
    )
    print(scoring.format_report(report))
    if report.report_path:
        print(f"Report saved to: {report.report_path}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: data processing and automated testing.",
    )
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("demo", help="run example calls of all functions")
    subparsers.add_parser("test", help="run all unit tests")

    for cmd, text in (("score", "run tests and produce a score report"),
                      ("all", "run demo, tests and scoring (default)")):
        sub = subparsers.add_parser(cmd, help=text)
        sub.add_argument("--employee-id", "-e", default=None,
                         help="employee ID of the submitter")
        sub.add_argument("--name", "-n", default=None,
                         help="name of the submitter")
        sub.add_argument("--output-dir", "-o", default=None,
                         help="directory for JSON reports (default: ./reports)")
        sub.add_argument("--no-save", action="store_true",
                         help="do not write the JSON report file")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    employee_id = getattr(args, "employee_id", None)
    name = getattr(args, "name", None)
    if employee_id is not None:
        employee_id = employee_id.strip() or None
    if name is not None:
        name = name.strip() or None
    output_dir = getattr(args, "output_dir", None)
    save = not getattr(args, "no_save", False)

    if command == "demo":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(employee_id, name, output_dir, save)

    # command == "all"
    code = run_demo()
    print()
    test_code = run_tests()
    print()
    score_code = run_score(employee_id, name, output_dir, save)
    if test_code != 0:
        return test_code
    return score_code


if __name__ == "__main__":
    sys.exit(main())
