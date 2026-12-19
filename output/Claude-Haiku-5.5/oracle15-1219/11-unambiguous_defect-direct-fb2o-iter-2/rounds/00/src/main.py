"""Command-line entry point.

Usage (from the project root):
    python -m src.main [all|demo|test|score] [--employee-id ID] [--name NAME]
                       [--output PATH]

Commands:
    all    run the demo, the unit tests and the scoring (default)
    demo   show examples of every data processing function
    test   run all unit tests under tests/
    score  run the local scoring script and print the score report
"""

import argparse
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

for _path in (SRC_DIR, PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Print examples of each data processing function."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3.5, 2) =", utils.compare_numbers(3.5, 2))

    print("== Conditional Filter ==")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("== Unique List Extractor ==")
    print("extract_unique([3, 1, 3, 2, 1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("== Recursive Replacer ==")
    config = {"a": "{x}", "b": ["{x}", {"c": "{x}"}], "d": 1}
    print("recursive_replace(config, '{x}', 'X') =",
          utils.recursive_replace(config, "{x}", "X"))

    print("== Batch Mapper & Replacer ==")
    print("batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'kitten', 'dog': 'puppy'}) =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitten", "dog": "puppy"}))
    return 0


def run_tests():
    """Run all unit tests under tests/ and return 0 on success, 1 otherwise."""
    if not os.path.isdir(TESTS_DIR):
        print("No tests directory found.")
        return 1
    for path in (PROJECT_ROOT, SRC_DIR, TESTS_DIR):
        if path not in sys.path:
            sys.path.insert(0, path)
    suite = unittest.defaultTestLoader.discover(
        start_dir=TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(identity, output_path):
    """Run the scoring script, print the report and return 0 on full success."""
    report = scoring.run_scoring(identity=identity, output_path=output_path)
    print(scoring.format_report(report))
    if output_path:
        print(f"Report saved to {output_path}")
    all_passed = report["total_tests"] > 0 and report["total_passed"] == report["total_tests"]
    return 0 if all_passed else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Localized data processing and automated testing platform."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["all", "demo", "test", "score"],
        help="command to run (default: all)",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="submitter employee ID")
    parser.add_argument("--name", default=None, help="submitter name")
    parser.add_argument("--output", default=None,
                        help="path to archive the JSON score report")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = {}
    if args.employee_id:
        identity["employee_id"] = args.employee_id
    if args.name:
        identity["name"] = args.name
    if identity:
        print("Submitter: " + ", ".join(f"{k}={v}" for k, v in identity.items()))

    exit_code = 0
    if args.command in ("all", "demo"):
        exit_code |= run_demo()
    if args.command in ("all", "test"):
        exit_code |= run_tests()
    if args.command in ("all", "score"):
        exit_code |= run_score(identity, args.output)
    return 1 if exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
