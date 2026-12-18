"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py run --user-id E1001 --name "Alice"
    python src/main.py demo
    python src/main.py compare 3 5
    python src/main.py unique a b a c
    python src/main.py add 10 5
"""

import argparse
import os
import sys
from typing import List, Optional

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def _parse_number(text: str):
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"not a number: {text!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other user identifier")
    parser.add_argument("--name", dest="name", default=None,
                        help="User name for result archiving")

    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="Run all unit tests and produce a score report")
    p_run.add_argument("--no-save", action="store_true",
                       help="Do not archive the report to results/")
    p_run.add_argument("--user-id", dest="user_id", default=argparse.SUPPRESS)
    p_run.add_argument("--name", dest="name", default=argparse.SUPPRESS)

    sub.add_parser("demo", help="Show examples of every data processing function")

    p_cmp = sub.add_parser("compare", help="Compare two numbers (-1/0/1)")
    p_cmp.add_argument("a", type=_parse_number)
    p_cmp.add_argument("b", type=_parse_number)

    p_uniq = sub.add_parser("unique", help="Print values occurring exactly once")
    p_uniq.add_argument("values", nargs="+")

    p_add = sub.add_parser("add", help="Add n to x using a generated adder")
    p_add.add_argument("n", type=_parse_number)
    p_add.add_argument("x", type=_parse_number)

    return parser


def cmd_run(args: argparse.Namespace) -> int:
    return scoring.main_score(
        user_id=getattr(args, "user_id", None),
        name=getattr(args, "name", None),
        save=not getattr(args, "no_save", False),
    )


def cmd_demo(_args: argparse.Namespace) -> int:
    print("compare_numbers(3, 5)  ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)  ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)  ->", utils.compare_numbers(7, 5))
    print("filter_data([1..6], even) ->",
          utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    print("create_adder(10)(5)    ->", utils.create_adder(10)(5))
    print("extract_unique           ->",
          utils.extract_unique(["a", "b", "a", "c", "b", "d"]))
    print("recursive_replace        ->",
          utils.recursive_replace({"k": [1, {"x": 1}], "y": 2}, 1, 100))
    print("batch_map_replace        ->",
          utils.batch_map_replace(["red", "blue", "green"],
                                  {"red": "R", "blue": "B"}))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    print(utils.compare_numbers(args.a, args.b))
    return 0


def cmd_unique(args: argparse.Namespace) -> int:
    print(" ".join(utils.extract_unique(args.values)))
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    print(utils.create_adder(args.n)(args.x))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        # One-click default: run everything.
        args.command = "run"
        args.no_save = False
        return cmd_run(args)

    handlers = {
        "run": cmd_run,
        "demo": cmd_demo,
        "compare": cmd_compare,
        "unique": cmd_unique,
        "add": cmd_add,
    }
    try:
        return handlers[args.command](args)
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
