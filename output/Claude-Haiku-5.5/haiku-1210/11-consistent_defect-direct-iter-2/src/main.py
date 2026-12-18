"""Command-line entry point.

Usage examples (from the project root):
    python src/main.py --employee-id E001 --name "Alice"            # all: demo + tests + score
    python src/main.py --employee-id E001 --name "Alice" run        # demo only
    python src/main.py --employee-id E001 --name "Alice" test       # unit tests only
    python src/main.py --employee-id E001 --name "Alice" score      # scoring report only
"""

import argparse
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
TESTS = os.path.join(ROOT, "tests")

for _path in (ROOT, SRC):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import utils  # noqa: E402
import scoring  # noqa: E402


def print_banner(employee_id, name):
    print("=" * 60)
    print("Data Processing & Automated Testing Platform")
    print(f"Employee ID: {employee_id}    Name: {name}")
    print("=" * 60)


def run_demo():
    print("\n[Demo] Numeric comparison")
    print("compare_numbers(1, 2)  =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2)  =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2)  =", utils.compare_numbers(3, 2))

    print("\n[Demo] Conditional filter (keep even numbers)")
    print("filter_data([1,2,3,4], even) =", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("\n[Demo] Dynamic adder")
    add5 = utils.create_adder(5)
    print("create_adder(5)(10) =", add5(10))

    print("\n[Demo] Unique extractor")
    print("extract_unique(['a','b','a','c']) =", utils.extract_unique(["a", "b", "a", "c"]))

    print("\n[Demo] Recursive replacer")
    data = {"x": [1, {"y": 1}], "z": (1, 2)}
    print("recursive_replace(data, 1, 'ONE') =", utils.recursive_replace(data, 1, "ONE"))

    print("\n[Demo] Batch mapper & replacer")
    print("batch_map_replace(['cat','dog'], {'cat':'kitten','dog':'puppy'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "kitten", "dog": "puppy"}))


def run_tests():
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS, pattern="test_*.py", top_level_dir=TESTS)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.wasSuccessful()


def run_score(employee_id, name, report_dir):
    report = scoring.build_report(TESTS, employee_id=employee_id, name=name)
    print()
    print(scoring.format_report(report))
    path = scoring.save_report(report, report_dir)
    print(f"Report saved to: {path}")
    return report


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--employee-id", default="unknown",
                        help="Employee ID for identity marking and archiving.")
    parser.add_argument("--name", default="unknown",
                        help="Name of the submitting user.")
    parser.add_argument("--report-dir", default=os.path.join(ROOT, "reports"),
                        help="Directory where score reports are saved.")
    parser.add_argument("command", nargs="?", default="all",
                        choices=["all", "run", "test", "score"],
                        help="all (default): demo, tests and score; run: demo; "
                             "test: unit tests; score: scoring report.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    print_banner(args.employee_id, args.name)
    ok = True

    if args.command in ("all", "run"):
        run_demo()

    if args.command in ("all", "test"):
        print()
        ok = run_tests()

    if args.command in ("all", "score"):
        run_score(args.employee_id, args.name, args.report_dir)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
