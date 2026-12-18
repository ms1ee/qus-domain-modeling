"""Command-line entry point for the LocalDataOps platform.

Usage examples (run from the project root):

    python src/cli.py demo
    python src/cli.py test
    python src/cli.py --employee-id E1001 --name "Alice" score --format json
    python src/cli.py --employee-id E1001 --name "Alice" --output report.txt all

Global identity and output options must be given before the subcommand.
If no subcommand is given, ``all`` is executed.
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from scoring import (  # noqa: E402
    PLATFORM_NAME,
    PLATFORM_VERSION,
    build_report,
    render_report,
    run_tests,
)
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=f"{PLATFORM_NAME}: local data processing and automated testing.",
    )
    parser.add_argument("--employee-id", default=None,
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", default=None,
                        help="Name of the submitting user.")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format for the score report (default: text).")
    parser.add_argument("--output", default=None,
                        help="Write the score report to this file instead of stdout.")
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM_NAME} {PLATFORM_VERSION}")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.add_parser("demo", help="Run sample data processing operations.")
    sub.add_parser("test", help="Run all unit tests and show results.")
    sub.add_parser("score", help="Run tests and generate the score report.")
    sub.add_parser("all", help="Run demo, tests and score report (default).")
    return parser


def run_demo(out=sys.stdout):
    """Print results of sample operations from every module."""
    print("== Data Processing Demo ==", file=out)
    print(f"compare_numbers(3, 5)            -> {compare_numbers(3, 5)}", file=out)
    print(f"compare_numbers(7, 7)            -> {compare_numbers(7, 7)}", file=out)
    evens = filter_data(range(10), lambda x: x % 2 == 0)
    print(f"filter_data(range(10), is_even)  -> {evens}", file=out)
    add5 = create_adder(5)
    print(f"create_adder(5)(10)              -> {add5(10)}", file=out)
    print(f"extract_unique([1,2,1,3,2])      -> {extract_unique([1, 2, 1, 3, 2])}", file=out)
    nested = {"a": [1, "x", {"b": "x"}], "c": ("x", 2)}
    print(f"recursive_replace(nested,'x','y')-> "
          f"{recursive_replace(nested, 'x', 'y')}", file=out)
    print(f"batch_map_replace(['cat','dog'], "
          f"{{'cat':'feline'}})             -> "
          f"{batch_map_replace(['cat', 'dog'], {'cat': 'feline'})}", file=out)
    return 0


def run_test_command(out=sys.stdout):
    """Run the test suite and print a summary; return exit code."""
    test_run = run_tests()
    if test_run.output:
        print(test_run.output, file=out)
    if not test_run.all_tests:
        print("No tests found in the tests/ directory.", file=out)
    print(f"Ran {test_run.total} tests: {test_run.failures} failure(s), "
          f"{test_run.errors} error(s).", file=out)
    print("Status: " + ("PASSED" if test_run.success else "FAILED"), file=out)
    return 0 if test_run.success else 1


def run_score_command(args, out=sys.stdout):
    """Run tests, build the report, and output it; return exit code."""
    test_run = run_tests()
    report = build_report(
        test_run,
        employee_id=args.employee_id,
        name=args.name,
        command=" ".join(sys.argv),
    )
    rendered = render_report(report, args.format)
    if args.output:
        out_dir = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(out_dir, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(rendered + "\n")
        print(f"Score report written to {args.output}", file=out)
    else:
        print(rendered, file=out)
    return 0 if test_run.success else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "demo":
        return run_demo()
    if command == "test":
        return run_test_command()
    if command == "score":
        return run_score_command(args)
    if command == "all":
        code_demo = run_demo()
        code_test = run_test_command()
        code_score = run_score_command(args)
        return 0 if (code_demo == 0 and code_test == 0 and code_score == 0) else 1
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
