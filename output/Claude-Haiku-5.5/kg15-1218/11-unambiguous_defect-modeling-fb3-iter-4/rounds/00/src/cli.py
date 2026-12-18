"""Command-line interface of the platform.

Usage (from the project root):
    python -m src [--employee-id ID] [--name NAME] [--archive PATH] [COMMAND]

Commands:
    all    run the demo, the unit tests and the scoring script (default)
    demo   show every data processing operation with sample data
    test   run the unit tests in tests/
    score  run the tests and print the local score report
    info   print platform information
"""

import argparse
import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402
from core import (  # noqa: E402
    TESTS_DIR,
    CommandExecution,
    Platform,
    UserIdentity,
    append_execution_record,
    now_iso,
)

PLATFORM = Platform()


def cmd_info():
    """Print platform information."""
    print(f"Name           : {PLATFORM.name}")
    print(f"Version        : {PLATFORM.version}")
    print(f"Execution mode : {PLATFORM.execution_mode}")
    return 0


def run_demo():
    """Run every data processing operation on sample data and print the results."""
    try:
        print("== Numeric comparator ==")
        print(f"compare_numbers(3, 5)   = {utils.compare_numbers(3, 5)}")
        print(f"compare_numbers(5, 5)   = {utils.compare_numbers(5, 5)}")
        print(f"compare_numbers(7, 2.5) = {utils.compare_numbers(7, 2.5)}")

        print("== Conditional filter ==")
        print(f"filter_data([1, -2, 3, -4, 5], x > 0) = "
              f"{utils.filter_data([1, -2, 3, -4, 5], lambda x: x > 0)}")

        print("== Dynamic adder generator ==")
        add_ten = utils.create_adder(10)
        print(f"create_adder(10)(5) = {add_ten(5)}")

        print("== Unique list extractor ==")
        print(f"extract_unique(['a', 'b', 'a', 'c', 'b']) = "
              f"{utils.extract_unique(['a', 'b', 'a', 'c', 'b'])}")

        print("== Recursive replacer ==")
        sample = {"env": "dev", "services": ["dev", {"db": "dev"}], "port": 8080}
        print(f"recursive_replace({sample}, 'dev', 'prod') = "
              f"{utils.recursive_replace(sample, 'dev', 'prod')}")

        print("== Batch mapper & replacer ==")
        print(f"batch_map_replace(['cat', 'dog', 'bird'], {{'cat': 'feline', 'dog': 'canine'}}) = "
              f"{utils.batch_map_replace(['cat', 'dog', 'bird'], {'cat': 'feline', 'dog': 'canine'})}")
        return 0
    except Exception as exc:  # pragma: no cover - defensive
        print(f"demo failed: {exc}", file=sys.stderr)
        return 1


def run_tests():
    """Discover and run the unit tests in tests/ with verbose output."""
    if not Path(TESTS_DIR).is_dir():
        print(f"error: tests directory not found: {TESTS_DIR}", file=sys.stderr)
        return 2
    import unittest

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern="test_*.py",
        top_level_dir=str(TESTS_DIR),
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def _run_score(identity, output):
    report = scoring.generate_report(identity, output=output)
    print(scoring.format_report(report))
    return 0 if scoring.is_perfect(report) else 1


def _dispatch(command, identity, output):
    if command == "info":
        return cmd_info()
    if command == "demo":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return _run_score(identity, output)
    if command == "all":
        codes = [run_demo(), run_tests(), _run_score(identity, output)]
        return max(codes)
    raise ValueError(f"unknown command: {command}")


def _add_common_options(parser, default):
    parser.add_argument(
        "--employee-id", dest="employee_id", default=default,
        help="Employee ID of the submitter (recorded in reports and archive)",
    )
    parser.add_argument(
        "--name", default=default,
        help="Name of the submitter (recorded in reports and archive)",
    )
    parser.add_argument(
        "--archive", default=default, metavar="PATH",
        help="Append a JSON-lines execution record to PATH",
    )


def build_parser():
    """Build the argument parser with all commands."""
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    _add_common_options(parser, None)

    # Subcommands accept the common options too; SUPPRESS keeps values given
    # before the command name when the option is not repeated after it.
    common = argparse.ArgumentParser(add_help=False)
    _add_common_options(common, argparse.SUPPRESS)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.add_parser("all", parents=[common],
                   help="run demo, unit tests and scoring (default)").add_argument(
        "--output", default=None, metavar="PATH", help="save the score report as JSON")
    sub.add_parser("demo", parents=[common], help="run every operation with sample data")
    sub.add_parser("test", parents=[common], help="run the unit tests")
    score_parser = sub.add_parser("score", parents=[common], help="run tests and print the score")
    score_parser.add_argument("--output", default=None, metavar="PATH",
                              help="save the score report as JSON")
    sub.add_parser("info", parents=[common], help="print platform information")
    return parser


def main(argv=None):
    """Entry point. Returns the process exit code."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_args)

    identity = UserIdentity(
        employee_id=args.employee_id or "UNKNOWN",
        name=args.name or "UNKNOWN",
    )
    command = args.command or "all"
    output = getattr(args, "output", None)
    archive = getattr(args, "archive", None)
    command_line = " ".join(["python -m src"] + raw_args)

    started_at = now_iso()
    try:
        exit_code = _dispatch(command, identity, output)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        exit_code = 2

    record = CommandExecution(
        command_line=command_line,
        executed_at=started_at,
        exit_code=exit_code,
        employee_id=identity.employee_id,
        name=identity.name,
    )
    print(f"[execution] submitter={identity.name} ({identity.employee_id}) "
          f"command='{command_line}' exit_code={exit_code}")
    if archive:
        append_execution_record(record, archive)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
