"""Command-line entry point.

Usage examples (run from the project root):
    python -m src.cli all --employee-id E001 --name "Alice"
    python -m src.cli test
    python -m src.cli score --format json --output reports/score.json
    python -m src.cli process compare 1 2
    python -m src.cli process filter "[1, -2, 3]" 0 --comparison gt
"""

import argparse
import json
import operator
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

for _path in (SRC_DIR, TESTS_DIR, PROJECT_ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import scoring  # noqa: E402
import utils  # noqa: E402

COMPARISONS = {
    "gt": operator.gt,
    "lt": operator.lt,
    "ge": operator.ge,
    "le": operator.le,
    "eq": operator.eq,
    "ne": operator.ne,
}

PROCESS_OPERATIONS = ("compare", "add", "unique", "replace", "map", "filter")


def run_all_tests(tests_dir=TESTS_DIR):
    """Run every test_*.py in tests/. Returns True if all tests passed."""
    if not os.path.isdir(tests_dir):
        print(f"Tests directory not found: {tests_dir}", file=sys.stderr)
        return False
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test_*.py", top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


def _parse_json_values(raw_values):
    values = []
    for raw in raw_values:
        try:
            values.append(json.loads(raw))
        except json.JSONDecodeError:
            values.append(raw)
    return values


def run_process(operation, raw_values, comparison="gt"):
    """Execute a single utility operation and return its JSON-serializable result."""
    values = _parse_json_values(raw_values)

    def need(count):
        if len(values) != count:
            raise ValueError(f"'{operation}' expects {count} value(s), got {len(values)}")

    if operation == "compare":
        need(2)
        return utils.compare_numbers(values[0], values[1])
    if operation == "add":
        need(2)
        return utils.create_adder(values[0])(values[1])
    if operation == "unique":
        need(1)
        return utils.extract_unique(values[0])
    if operation == "replace":
        need(3)
        return utils.recursive_replace(values[0], values[1], values[2])
    if operation == "map":
        need(2)
        return utils.batch_map_replace(values[0], values[1])
    if operation == "filter":
        need(2)
        if comparison not in COMPARISONS:
            raise ValueError(f"unknown comparison: {comparison}")
        op = COMPARISONS[comparison]
        threshold = values[1]
        return utils.filter_data(values[0], lambda item: op(item, threshold))
    raise ValueError(f"unknown operation: {operation}")


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command")

    def add_identity_args(p):
        p.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
        p.add_argument("--name", default=None, help="Name of the submitter")
        p.add_argument("--format", choices=scoring.OUTPUT_FORMATS, default="text")
        p.add_argument("--output", default=None, help="Path to write the score report")

    p_all = sub.add_parser("all", help="Run all tests and then produce the score report (default)")
    add_identity_args(p_all)

    sub.add_parser("test", help="Run all unit tests")

    p_score = sub.add_parser("score", help="Produce the local score report")
    add_identity_args(p_score)

    p_proc = sub.add_parser("process", help="Execute a utility operation")
    p_proc.add_argument("operation", choices=PROCESS_OPERATIONS)
    p_proc.add_argument("values", nargs="*", help="JSON-encoded (or plain string) arguments")
    p_proc.add_argument(
        "--comparison",
        choices=sorted(COMPARISONS),
        default="gt",
        help="Comparison used by the filter operation",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "test":
        return 0 if run_all_tests() else 1

    if command == "score":
        _, text = scoring.run_scoring(
            PROJECT_ROOT, args.employee_id, args.name, args.format, args.output
        )
        print(text)
        return 0

    if command == "all":
        if args.command is None:
            args = parser.parse_args(["all"])
        print("Running unit tests...")
        tests_ok = run_all_tests()
        print()
        _, text = scoring.run_scoring(
            PROJECT_ROOT, args.employee_id, args.name, args.format, args.output
        )
        print(text)
        return 0 if tests_ok else 1

    if command == "process":
        try:
            result = run_process(args.operation, args.values, args.comparison)
        except (TypeError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
