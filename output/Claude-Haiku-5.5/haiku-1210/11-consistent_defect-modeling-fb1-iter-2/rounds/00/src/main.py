"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                       # demo + tests + score
    python src/main.py demo
    python src/main.py test
    python src/main.py --employee-id E001 --name "Alice" score
    python src/main.py --format json --output report.json score
"""

import argparse
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from scoring import (  # noqa: E402
    OUTPUT_FORMATS,
    TESTS_DIR,
    ScoringScript,
    UserIdentity,
)
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo() -> int:
    """Print a short demonstration of every processing function."""
    print("== Data Processing Demo ==")
    print("compare_numbers(3, 5)   =", compare_numbers(3, 5))
    print("compare_numbers(5, 5)   =", compare_numbers(5, 5))
    print("compare_numbers(7, 5)   =", compare_numbers(7, 5))

    values = [1, -2, 3, -4, 5]
    print("filter_data(positive)   =", filter_data(values, lambda x: x > 0))

    add_ten = create_adder(10)
    print("create_adder(10)(5)     =", add_ten(5))

    print("extract_unique          =", extract_unique(["a", "b", "a", "c", "b", "d"]))

    config = {"host": "$HOST", "nested": ["$HOST", {"url": "http://$HOST"}]}
    print("recursive_replace       =", recursive_replace(config, "$HOST", "localhost"))

    labels = {"status": "NEW", "tags": ["NEW", "OLD"]}
    mapping = {frozenset({"NEW", "FRESH"}): "CREATED", "OLD": "ARCHIVED"}
    print("batch_map_replace       =", batch_map_replace(labels, mapping))
    return 0


def run_tests() -> int:
    """Discover and run all unit tests in the tests/ directory."""
    print("== Unit Tests ==")
    suite = unittest.TestLoader().discover(
        start_dir=TESTS_DIR,
        pattern="test_*.py",
        top_level_dir=TESTS_DIR,
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def run_score(identity, output_format, output_path) -> int:
    """Generate and print (or write) the score report."""
    script = ScoringScript(identity=identity, output_format=output_format)
    report = script.run()
    text = report.render()
    if output_path:
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"Score report written to {output_path}")
    else:
        print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")
    parser.add_argument(
        "--format", choices=OUTPUT_FORMATS, default="text",
        help="Score report output format (default: text)",
    )
    parser.add_argument("--output", default=None, help="File to write the score report to")

    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("all", help="Run demo, tests and score (default)")
    subparsers.add_parser("demo", help="Run the processing function demo")
    subparsers.add_parser("test", help="Run all unit tests")
    subparsers.add_parser("score", help="Produce the local score report")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    identity = None
    if args.employee_id or args.name:
        identity = UserIdentity(args.employee_id or "", args.name or "")

    command = args.command or "all"

    if command == "demo":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(identity, args.format, args.output)

    # "all"
    codes = []
    codes.append(run_demo())
    print()
    codes.append(run_tests())
    print()
    codes.append(run_score(identity, args.format, args.output))
    return 0 if all(c == 0 for c in codes[:2]) else 1


if __name__ == "__main__":
    sys.exit(main())
