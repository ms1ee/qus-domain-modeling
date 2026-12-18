"""Command-line interface for the platform.

Usage examples:
    python -m src demo
    python -m src compare 3 7
    python -m src unique 1 2 2 3 1
    python -m src score --employee-id E1001 --name "Alice" --output report.json
"""

import argparse
import json
import os
import sys
from datetime import datetime
from typing import List, Optional

from . import PLATFORM_NAME, PLATFORM_VERSION
from .scoring import format_report, run_scoring
from .utils import (
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)

DEFAULT_OUTPUT = "submission_report.json"


def _parse_scalar(text: str):
    """Convert a command-line token to int, float or keep it as a string."""
    for converter in (int, float):
        try:
            return converter(text)
        except ValueError:
            continue
    return text


def _parse_number(text: str):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from exc


def _non_empty(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        raise argparse.ArgumentTypeError("value must not be empty")
    return stripped


def _cmd_compare(args: argparse.Namespace) -> int:
    result = compare_numbers(args.a, args.b)
    symbol = {-1: "<", 0: "==", 1: ">"}[result]
    print(f"{args.a} {symbol} {args.b} (result: {result})")
    return 0


def _cmd_unique(args: argparse.Namespace) -> int:
    values = [_parse_scalar(v) for v in args.values]
    print(json.dumps(extract_unique(values), ensure_ascii=False))
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION} - function demo")
    print("-" * 60)
    print("compare_numbers(3, 7)        ->", compare_numbers(3, 7))
    print(
        "filter_data([1..10], x>5)    ->",
        filter_data(list(range(1, 11)), lambda x: x > 5),
    )
    add5 = create_adder(5)
    print("create_adder(5)(10)          ->", add5(10))
    print(
        "extract_unique([1,2,2,3,1])  ->",
        extract_unique([1, 2, 2, 3, 1]),
    )
    config = {"env": "{{stage}}", "hosts": ["{{stage}}", "db"]}
    print(
        "recursive_replace(config)    ->",
        recursive_replace(config, "{{stage}}", "prod"),
    )
    print(
        "batch_map_replace(labels)    ->",
        batch_map_replace(["A", "B", "C"], {"A": "Alpha", "B": "Beta"}),
    )
    return 0


def _cmd_score(args: argparse.Namespace) -> int:
    report = run_scoring()
    print(format_report(report))

    submission = {
        "employeeId": args.employee_id or "anonymous",
        "name": args.name or "anonymous",
        "submittedAt": datetime.now().isoformat(timespec="seconds"),
        "command": {
            "commandName": "score",
            "parameters": " ".join(args.raw_argv),
            "executedAt": datetime.now().isoformat(timespec="seconds"),
        },
        "report": report.to_dict(),
    }

    output_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(output_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(submission, fh, indent=2, ensure_ascii=False)
    print(f"\nSubmission written to: {args.output}")

    if args.min_score is not None and report.total_score < args.min_score:
        print(
            f"Total score {report.total_score:.2f} is below required "
            f"minimum {args.min_score:.2f}"
        )
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} command-line interface",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {PLATFORM_VERSION}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_compare = sub.add_parser("compare", help="compare two numbers")
    p_compare.add_argument("a", type=_parse_number)
    p_compare.add_argument("b", type=_parse_number)
    p_compare.set_defaults(func=_cmd_compare)

    p_unique = sub.add_parser("unique", help="extract unique values in order")
    p_unique.add_argument("values", nargs="*")
    p_unique.set_defaults(func=_cmd_unique)

    p_demo = sub.add_parser("demo", help="run every processing function on sample data")
    p_demo.set_defaults(func=_cmd_demo)

    p_score = sub.add_parser(
        "score",
        help="run unit tests and produce the score report",
    )
    p_score.add_argument("--employee-id", type=_non_empty, default=None,
                         help="employee ID of the submitter")
    p_score.add_argument("--name", type=_non_empty, default=None,
                         help="name of the submitter")
    p_score.add_argument("--output", default=DEFAULT_OUTPUT,
                         help=f"path of the submission JSON (default: {DEFAULT_OUTPUT})")
    p_score.add_argument("--min-score", type=float, default=None,
                         help="exit with code 1 if the total score is below this value")
    p_score.set_defaults(func=_cmd_score)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    args.raw_argv = raw_argv
    try:
        return args.func(args)
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
