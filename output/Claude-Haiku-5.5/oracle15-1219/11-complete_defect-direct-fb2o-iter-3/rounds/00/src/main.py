"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                       # demo + full scoring
    python src/main.py demo
    python src/main.py test
    python src/main.py score --user-id E001 --name "Alice" --json reports/E001.json
    python src/main.py all --user-id E001 --name "Alice"
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo() -> int:
    """Execute every data processing function with sample inputs."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("\n== Conditional Filter ==")
    print("filter_data([1,2,3,4,5], even) =",
          utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0))

    print("\n== Dynamic Adder Generator ==")
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) =", add10(5))

    print("\n== Unique List Extractor ==")
    print("extract_unique([3,1,3,2,1]) =", utils.extract_unique([3, 1, 3, 2, 1]))

    print("\n== Recursive Replacer ==")
    nested = {"a": [1, 2, {"b": 2}], "c": (2, 3)}
    print("recursive_replace(nested, 2, 'X') =",
          utils.recursive_replace(nested, 2, "X"))

    print("\n== Batch Mapper & Replacer ==")
    print("batch_map_replace(['cat','dog'], {'cat':'feline','dog':'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def run_tests() -> int:
    """Run all unit tests in the tests/ directory."""
    return scoring.run_all_tests(TESTS_DIR)


def run_score(user_id, name, json_path=None) -> int:
    """Compute and print scores; optionally archive the report as JSON."""
    scores = scoring.compute_scores(TESTS_DIR)
    report = scoring.build_report(user_id, name, scores)
    print(scoring.format_report(report))
    if json_path:
        scoring.save_report(report, json_path)
        print(f"Report archived to: {json_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", dest="user_id", default="",
                        help="Employee ID or other user identifier")
    common.add_argument("--name", default="", help="User name")

    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("demo", parents=[common], help="Run demo of all functions")
    sub.add_parser("test", parents=[common], help="Run all unit tests")

    score_parser = sub.add_parser("score", parents=[common],
                                  help="Compute module pass rates and total score")
    score_parser.add_argument("--json", dest="json_path", default=None,
                              help="Path to archive the report as JSON")

    all_parser = sub.add_parser("all", parents=[common],
                                help="Run demo, tests and scoring")
    all_parser.add_argument("--json", dest="json_path", default=None,
                            help="Path to archive the report as JSON")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    json_path = getattr(args, "json_path", None)

    if args.user_id or args.name:
        print(f"Submitter: {args.user_id or '-'} {args.name or ''}".rstrip())

    if command == "demo":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(args.user_id, args.name, json_path)
    if command == "all":
        code = run_demo()
        print()
        test_code = run_tests()
        print()
        score_code = run_score(args.user_id, args.name, json_path)
        return 0 if code == 0 and test_code == 0 and score_code == 0 else 1
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
