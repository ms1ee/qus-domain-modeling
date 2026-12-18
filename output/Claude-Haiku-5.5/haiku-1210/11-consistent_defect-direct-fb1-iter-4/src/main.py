"""Command-line entry point.

Examples:
    python -m src.main --id E1001 --name Alice
    python -m src.main --mode demo
    python -m src.main --mode test --output-json reports/score.json
"""

import argparse
import sys

from src import scoring
from src.utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def run_demo() -> None:
    print("== Data Processing Demo ==")
    print("compare_numbers(1, 2)        ->", compare_numbers(1, 2))
    print("compare_numbers(3, 3)        ->", compare_numbers(3, 3))
    print("compare_numbers(5, 2)        ->", compare_numbers(5, 2))
    print("filter_data([1,2,3,4], even) ->", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = create_adder(10)
    print("create_adder(10)(5)          ->", add10(5))
    print("extract_unique([1,2,2,3,1,4])->", extract_unique([1, 2, 2, 3, 1, 4]))
    print("recursive_replace(...)       ->",
          recursive_replace({"a": [1, "x", {"b": "x"}], "c": "x"}, "x", "y"))
    print("batch_map_replace(...)       ->",
          batch_map_replace(["cat", "dog", ["cat"]], {"cat": "feline", "dog": "canine"}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--id", dest="user_id", default=None,
                        help="Employee ID or other user identifier")
    parser.add_argument("--name", dest="user_name", default=None,
                        help="User name for result archiving")
    parser.add_argument("--mode", choices=["all", "demo", "test"], default="all",
                        help="Run demo, tests, or both (default: all)")
    parser.add_argument("--output-json", dest="output_json", default=None,
                        help="Path to save the score report as JSON")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    print(f"Submission by: id={args.user_id or 'N/A'}, name={args.user_name or 'N/A'}")

    if args.mode in ("all", "demo"):
        run_demo()

    if args.mode in ("all", "test"):
        result = scoring.score(
            user_id=args.user_id,
            user_name=args.user_name,
            output_json=args.output_json,
        )
        return 0 if result["total_score"] == 100.0 else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
