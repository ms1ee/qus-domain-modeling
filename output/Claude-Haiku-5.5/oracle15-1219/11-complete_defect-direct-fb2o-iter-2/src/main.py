"""Command-line entry point.

Examples:
    python src/main.py all --employee-id E001 --name "Alice"
    python src/main.py demo
    python src/main.py test
    python src/main.py score --employee-id E001 --name Alice --output reports/score.json
"""

import argparse
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from scoring import run_scoring  # noqa: E402


def run_demo(employee_id: str, name: str) -> int:
    """Execute every utility function with sample data and print the results."""
    print(f"=== Demo (employee_id={employee_id or '-'}, name={name or '-'}) ===")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))
    print("extract_unique(['a','b','a','c','b']) =",
          utils.extract_unique(["a", "b", "a", "c", "b"]))
    print("recursive_replace({'k': [1, {'x': 1}]}, 1, 100) =",
          utils.recursive_replace({"k": [1, {"x": 1}]}, 1, 100))
    print("batch_map_replace(['US', 'CN', 'XX'], {'US': 'USA', 'CN': 'China'}) =",
          utils.batch_map_replace(["US", "CN", "XX"], {"US": "USA", "CN": "China"}))
    return 0


def run_tests() -> int:
    """Run all unit tests in the tests/ directory."""
    if not TESTS_DIR.is_dir():
        print(f"Tests directory not found: {TESTS_DIR}")
        return 1
    suite = unittest.TestLoader().discover(start_dir=str(TESTS_DIR), top_level_dir=str(ROOT_DIR))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser() -> argparse.ArgumentParser:
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--employee-id", default="", help="Employee ID for result archiving")
    identity.add_argument("--name", default="", help="Submitter name for result archiving")

    parser = argparse.ArgumentParser(
        description="Local data processing and automated testing platform."
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("all", parents=[identity], help="Run demo, tests and scoring")
    sub.add_parser("demo", parents=[identity], help="Run demo of all functions")
    sub.add_parser("test", parents=[identity], help="Run unit tests")
    score = sub.add_parser("score", parents=[identity], help="Run local scoring")
    score.add_argument("--output", default="", help="Optional path to write JSON report")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    employee_id = getattr(args, "employee_id", "")
    name = getattr(args, "name", "")
    output = getattr(args, "output", "")

    exit_code = 0
    if command in ("demo", "all"):
        exit_code |= run_demo(employee_id, name)
    if command in ("test", "all"):
        exit_code |= run_tests()
    if command in ("score", "all"):
        run_scoring(TESTS_DIR, employee_id=employee_id, name=name, output=output)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
