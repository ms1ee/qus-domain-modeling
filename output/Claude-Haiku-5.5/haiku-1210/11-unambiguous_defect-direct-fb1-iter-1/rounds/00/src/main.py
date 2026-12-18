"""One-click command-line entry point for the platform."""

import argparse
import os
import sys
import unittest

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SRC_DIR)
for _p in (_ROOT_DIR, _SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
import scoring  # noqa: E402

TESTS_DIR = os.path.join(_ROOT_DIR, "tests")


def run_tests():
    """Run all unit tests in tests/. Returns True if all passed."""
    if not os.path.isdir(TESTS_DIR):
        print(f"Tests directory not found: {TESTS_DIR}")
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(TESTS_DIR, pattern="test_*.py", top_level_dir=TESTS_DIR)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_demo():
    """Print examples of every public function."""
    print("--- compare_numbers ---")
    print(compare_numbers(3, 5), compare_numbers(5, 5), compare_numbers(7, 2.5))

    print("--- filter_data ---")
    print(filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))

    print("--- create_adder ---")
    add10 = create_adder(10)
    print(add10(5), add10(-2.5))

    print("--- extract_unique ---")
    print(extract_unique(["a", "b", "a", "c", "b"]))

    print("--- recursive_replace ---")
    config = {"host": "$ENV", "ports": [8080, "$ENV"], "nested": {"name": "$ENV"}}
    print(recursive_replace(config, "$ENV", "prod"))

    print("--- batch_map_replace ---")
    labels = {"A": "Alpha", "B": "Beta"}
    print(batch_map_replace(["A", "B", "C"], labels))
    print(batch_map_replace({"x": "A", "y": "B"}, labels))
    print(batch_map_replace("B", labels))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Data processing and automated testing platform.")
    parser.add_argument("--name", default=None, help="Participant name for identity marking")
    parser.add_argument("--id", dest="employee_id", default=None, help="Employee ID for identity marking")
    parser.add_argument(
        "--mode",
        choices=["all", "demo", "test", "score"],
        default="all",
        help="What to run (default: all)",
    )
    args = parser.parse_args(argv)

    print(f"Participant: name={args.name or '-'} id={args.employee_id or '-'}")

    exit_code = 0
    if args.mode in ("all", "demo"):
        run_demo()

    if args.mode in ("all", "test"):
        print("\n=== Running unit tests ===")
        if not run_tests():
            exit_code = 1

    if args.mode in ("all", "score"):
        print("\n=== Scoring ===")
        scoring.run_scoring(args.name, args.employee_id)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
