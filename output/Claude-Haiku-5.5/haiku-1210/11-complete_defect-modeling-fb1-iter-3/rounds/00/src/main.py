"""Command-line entry point of the data processing and testing platform.

Examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py test                  # run unit tests only
    python src/main.py score -e E1001 -n Ann # score and archive with identity
    python src/main.py score --format json
"""

import argparse
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402

COMMANDS = ("all", "demo", "test", "score")


def run_demo():
    """Print examples of every data processing function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            =", utils.compare_numbers(5, 5))
    print("filter_data([1,2,3,4], even)     =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5)              =", add10(5))
    print("extract_unique([3,1,3,2,1])      =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'a', 'z') =",
          utils.recursive_replace({"k": ["a", ["a", "b"]], "m": "a"}, "a", "z"))
    print("batch_map_replace(['cat','dog'], map) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    print()


def run_tests(verbosity=2):
    """Run the unit tests with verbose output. Returns True if all passed."""
    suite = scoring.discover_suite(scoring.TESTS_DIR)
    if suite.countTestCases() == 0:
        print("No tests found in {}".format(scoring.TESTS_DIR))
        return True
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return result.wasSuccessful()


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Data processing and automated testing platform.")
    parser.add_argument("command", nargs="?", default="all", choices=COMMANDS,
                        help="all: demo+tests+score (default); demo; test; score")
    parser.add_argument("-e", "--employee-id", default=None,
                        help="employee ID of the submitter")
    parser.add_argument("-n", "--name", dest="user_name", default=None,
                        help="name of the submitter")
    parser.add_argument("--format", dest="output_format", choices=("text", "json"),
                        default="text", help="score report output format")
    parser.add_argument("--reports-dir", default=scoring.REPORTS_DIR,
                        help="directory for archived score reports")
    parser.add_argument("--no-save", action="store_true",
                        help="do not archive the score report")
    return parser


def main(argv=None):
    """Run the platform CLI. Returns the process exit code."""
    args = build_parser().parse_args(argv)
    ok = True

    if args.command in ("all", "demo"):
        run_demo()

    if args.command in ("all", "test"):
        ok = run_tests() and ok

    if args.command in ("all", "score"):
        report = scoring.evaluate(scoring.TESTS_DIR, args.employee_id, args.user_name)
        print(scoring.render(report, args.output_format))
        if not args.no_save:
            path = scoring.save_report(report, args.reports_dir)
            print("Report archived to: {}".format(path))
        ok = report["allPassed"] and ok

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
