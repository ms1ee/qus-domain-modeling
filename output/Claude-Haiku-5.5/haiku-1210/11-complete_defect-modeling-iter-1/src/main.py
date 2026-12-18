"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py demo
    python src/main.py test
    python src/main.py score --employee-id E1001 --name "Alice"
    python src/main.py run --employee-id E1001 --name "Alice"
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import utils  # noqa: E402
from models import PLATFORM, CommandExecution, Submitter  # noqa: E402
from scoring import (  # noqa: E402
    REPORTS_DIR,
    TESTS_DIR,
    build_score_report,
    format_report,
    run_unit_tests,
    write_report,
)


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", default=None, help="Employee ID of the submitter")
    parser.add_argument("--name", default=None, help="Name of the submitter")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=f"{PLATFORM.name} v{PLATFORM.version}. {PLATFORM.description}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser("demo", help="Show examples of every processing function")
    _add_common_options(demo_parser)

    test_parser = subparsers.add_parser("test", help="Run all unit tests in tests/")
    _add_common_options(test_parser)

    score_parser = subparsers.add_parser("score", help="Run tests and output a local score report")
    _add_common_options(score_parser)
    score_parser.add_argument("--output-dir", default=None, help="Directory to archive the JSON report")

    run_parser = subparsers.add_parser("run", help="Run demo, unit tests and score report")
    _add_common_options(run_parser)
    run_parser.add_argument("--output-dir", default=None, help="Directory to archive the JSON report")

    return parser


def run_demo() -> None:
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("filter_data(evens)           =", utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)          =", add_ten(5))
    print("extract_unique              =", utils.extract_unique(["a", "b", "a", "c", "b"]))
    print(
        "recursive_replace           =",
        utils.recursive_replace({"k": [1, "x", {"n": "x"}]}, "x", "y"),
    )
    print(
        "batch_map_replace           =",
        utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "feline", "dog": "canine"}),
    )


def append_execution_log(command: str, parameters: str, output_dir: Path = REPORTS_DIR) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    record = CommandExecution(command=command, parameters=parameters, executed_at=datetime.now())
    with (output_dir / "execution_log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")


def main(argv: Optional[List[str]] = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(raw_args)

    submitter = None
    if args.employee_id or args.name:
        submitter = Submitter(employee_id=args.employee_id or "", name=args.name or "")

    append_execution_log(args.command, " ".join(raw_args))

    output_dir = Path(args.output_dir) if getattr(args, "output_dir", None) else REPORTS_DIR

    if args.command == "demo":
        run_demo()
        return 0

    if args.command == "test":
        return run_unit_tests(TESTS_DIR)

    if args.command == "score":
        report = build_score_report(TESTS_DIR, submitter)
        print(format_report(report))
        path = write_report(report, output_dir)
        print(f"Report archived at: {path}")
        return 0

    if args.command == "run":
        print("== Demo ==")
        run_demo()
        print("\n== Unit Tests ==")
        exit_code = run_unit_tests(TESTS_DIR)
        print("\n== Score Report ==")
        report = build_score_report(TESTS_DIR, submitter)
        print(format_report(report))
        path = write_report(report, output_dir)
        print(f"Report archived at: {path}")
        return exit_code

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
