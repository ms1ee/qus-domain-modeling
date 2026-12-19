"""Command-line entry point.

Usage:
    python src/cli.py [--user-id ID] [--name NAME] [--report PATH] {run,test,all}

    run   - execute demonstration of all data processing functions
    test  - run unit tests and print the local score report
    all   - run demonstration and then tests (default)

Exit code is 0 when all tests pass, 1 otherwise.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(HERE)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if HERE not in sys.path:
    sys.path.insert(0, HERE)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo(identity_text=""):
    """Execute every data processing function on sample data and print results."""
    print("== Data Processing Demo ==" + identity_text)
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5.5)      =", utils.compare_numbers(7, 5.5))

    values = [1, 2, 3, 4, 5, 6]
    print("filter_data(even)            =", utils.filter_data(values, lambda x: x % 2 == 0))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)          =", add_ten(5))

    print("extract_unique([1,2,2,3,1,4]) =", utils.extract_unique([1, 2, 2, 3, 1, 4]))

    config = {"env": "{ENV}", "paths": ["{ENV}/a", {"deep": "{ENV}"}], "count": 3}
    print("recursive_replace(config)    =",
          utils.recursive_replace(config, "{ENV}", "prod"))

    print("batch_map_replace(labels)    =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests(args):
    """Run the unit tests, print the score report and optionally save it."""
    report = scoring.evaluate(TESTS_DIR, user_id=args.user_id, name=args.name)
    scoring.print_report(report)
    if args.report:
        path = scoring.save_report(report, args.report)
        print(f"Report saved to: {path}")
    return 0 if report["all_passed"] else 1


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", dest="user_id", default=None,
                        help="employee ID or other user identifier")
    common.add_argument("--name", dest="name", default=None,
                        help="user name")
    common.add_argument("--report", dest="report", default=None,
                        help="path to write the JSON score report")

    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", parents=[common], help="run demonstration of all functions")
    sub.add_parser("test", parents=[common], help="run unit tests and show score")
    sub.add_parser("all", parents=[common], help="run demo and tests (default)")
    parser.set_defaults(command="all")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = ""
    if args.user_id or args.name:
        identity = f" [user_id={args.user_id or '-'}, name={args.name or '-'}]"

    if args.command == "run":
        return run_demo(identity)
    if args.command == "test":
        return run_tests(args)
    # all
    run_demo(identity)
    print()
    return run_tests(args)


if __name__ == "__main__":
    sys.exit(main())
