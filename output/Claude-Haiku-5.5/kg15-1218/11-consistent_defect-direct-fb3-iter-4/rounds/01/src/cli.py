"""Command-line interface.

Usage (from project root):
    python -m src run   [--name NAME] [--id ID]
    python -m src score [--name NAME] [--id ID] [--output PATH]
    python -m src demo
"""
import argparse
import sys

from . import utils
from .scoring import build_report, format_report, run_module_tests, write_report, discover_tests


def run_demo():
    """Print a demonstration of every utility function."""
    print("Numeric comparator:")
    print("  compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("  compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("  compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("Conditional filter:")
    print("  filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("Dynamic adder:")
    add_five = utils.create_adder(5)
    print("  create_adder(5)(10) =", add_five(10))

    print("Unique extractor:")
    print("  extract_unique([1, 2, 2, 3, 1, 4]) =",
          utils.extract_unique([1, 2, 2, 3, 1, 4]))

    print("Recursive replacer:")
    print("  recursive_replace({'a': [1, 'x', {'b': 'x'}]}, 'x', 'y') =",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))

    print("Batch mapper & replacer:")
    print("  batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'kitty', 'dog': 'puppy'}) =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}))


def _print_identity(args):
    print(f"Name: {args.name}  ID: {args.id}")


def cmd_demo(args):
    run_demo()
    return 0


def cmd_run(args):
    """Run the demo and all unit tests in one command."""
    _print_identity(args)
    run_demo()
    print()
    groups = discover_tests()
    if not groups:
        print("No tests found.")
        return 1
    all_ok = True
    for module in sorted(groups):
        result = run_module_tests(groups[module])
        status = "PASS" if result["all_passed"] else "FAIL"
        print(f"[{status}] {module}: {result['passed']}/{result['total']} passed")
        if not result["all_passed"]:
            all_ok = False
            print(result["output"])
    print("Overall:", "ALL PASSED" if all_ok else "FAILURES DETECTED")
    return 0 if all_ok else 1


def cmd_score(args):
    _print_identity(args)
    report = build_report(name=args.name, identity=args.id)
    print(format_report(report))
    if args.output:
        write_report(report, args.output)
        print(f"Report written to {args.output}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--name", default="anonymous", help="user name")
    identity.add_argument("--id", default="N/A", help="employee ID")

    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", parents=[identity],
                           help="run demo and all unit tests")
    p_run.set_defaults(func=cmd_run)

    p_score = sub.add_parser("score", parents=[identity],
                             help="run tests and print a score report")
    p_score.add_argument("--output", default=None,
                         help="path to archive the JSON report")
    p_score.set_defaults(func=cmd_score)

    p_demo = sub.add_parser("demo", help="show function examples")
    p_demo.set_defaults(func=cmd_demo)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
