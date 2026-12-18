"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py demo --employee-id E001 --name Alice
    python src/main.py test --employee-id E001 --name Alice
    python src/main.py score --employee-id E001 --name Alice --output reports/score.json
    python src/main.py all --employee-id E001 --name Alice --output reports/score.json
"""

import argparse
import datetime
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from score import TESTS_DIR, ensure_src_on_path, run_scoring  # noqa: E402

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PROJECT_OBJECTIVE = (
    "Enable local execution and automated verification of common data "
    "processing, transformation and validation operations via the command line."
)


def log_command(command_name: str, params: dict, employee_id, name) -> None:
    """Print a command header with identity and execution time."""
    executed_at = datetime.datetime.now().isoformat(timespec="seconds")
    identity = f"{employee_id or '-'} / {name or '-'}"
    params_text = ", ".join(f"{k}={v}" for k, v in params.items() if v is not None)
    print(f"[{PLATFORM_NAME} v{PLATFORM_VERSION}]")
    print(f"Command : {command_name} {params_text}".rstrip())
    print(f"User    : {identity}")
    print(f"Time    : {executed_at}")
    print("-" * 60)


def run_demo() -> int:
    """Execute every processing function with sample data and print results."""
    print("Numeric comparison:")
    print(f"  compare_numbers(3, 5)  = {utils.compare_numbers(3, 5)}")
    print(f"  compare_numbers(5, 5)  = {utils.compare_numbers(5, 5)}")
    print(f"  compare_numbers(7, 5)  = {utils.compare_numbers(7, 5)}")

    print("Conditional filter:")
    print(f"  even numbers in 1..10  = {utils.filter_data(range(1, 11), lambda x: x % 2 == 0)}")

    print("Dynamic adder:")
    add_five = utils.create_adder(5)
    print(f"  create_adder(5)(10)    = {add_five(10)}")

    print("Unique extraction:")
    print(f"  extract_unique([3,1,3,2,1]) = {utils.extract_unique([3, 1, 3, 2, 1])}")

    print("Recursive replacement:")
    template = {"title": "x", "items": ["x", {"nested": "x"}], "count": 2}
    print(f"  recursive_replace(...) = {utils.recursive_replace(template, 'x', 'y')}")

    print("Batch mapping:")
    labels = {"cat": "feline", "dog": "canine"}
    print(f"  batch_map_replace(['cat','dog','bird'], labels) = "
          f"{utils.batch_map_replace(['cat', 'dog', 'bird'], labels)}")
    return 0


def run_unit_tests(verbosity: int = 2) -> int:
    """Discover and run all unit tests under tests/. Returns an exit code."""
    ensure_src_on_path()
    if not TESTS_DIR.is_dir():
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(TESTS_DIR),
        pattern="test_*.py",
        top_level_dir=str(TESTS_DIR),
    )
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID of the user submitting the run")
    common.add_argument("--name", dest="name", default=None,
                        help="Name of the user submitting the run")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}. {PROJECT_OBJECTIVE}",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    sub.add_parser("demo", parents=[common], help="Run all data processing functions with sample data")
    sub.add_parser("test", parents=[common], help="Run all automated unit tests")

    p_score = sub.add_parser("score", parents=[common], help="Compute module pass rates and scores")
    p_score.add_argument("--output", default=None, help="Path to save the score report as JSON")

    p_all = sub.add_parser("all", parents=[common], help="Run demo, tests and scoring")
    p_all.add_argument("--output", default=None, help="Path to save the score report as JSON")
    return parser


def main(argv=None) -> int:
    """Program entry point. Returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        log_command("demo", {}, args.employee_id, args.name)
        return run_demo()

    if args.command == "test":
        log_command("test", {}, args.employee_id, args.name)
        return run_unit_tests()

    if args.command == "score":
        log_command("score", {"output": args.output}, args.employee_id, args.name)
        run_scoring(employee_id=args.employee_id, name=args.name, output=args.output)
        return 0

    if args.command == "all":
        log_command("all", {"output": args.output}, args.employee_id, args.name)
        status = run_demo()
        print("-" * 60)
        test_status = run_unit_tests()
        print("-" * 60)
        run_scoring(employee_id=args.employee_id, name=args.name, output=args.output)
        return 0 if (status == 0 and test_status == 0) else 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
