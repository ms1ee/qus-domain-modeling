"""Command-line interface of the platform.

Usage examples (run from the project root):
    python src/cli.py run --employee-id E1001 --name "Alice"
    python src/cli.py run --format json --output reports/score.json
    python src/cli.py test
    python src/cli.py score --format json
    python src/cli.py demo
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from datetime import datetime
from typing import Optional

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from models import PLATFORM_NAME, PLATFORM_VERSION, ExecutionRun, UserIdentity  # noqa: E402
from scoring import evaluate, render_report, render_text  # noqa: E402
import utils  # noqa: E402


def add_common_options(parser: argparse.ArgumentParser, suppress: bool) -> None:
    """Add identity/output options. Subcommand copies use SUPPRESS defaults so
    that options given before the subcommand are not overwritten."""
    default = argparse.SUPPRESS if suppress else None
    fmt_default = argparse.SUPPRESS if suppress else None
    parser.add_argument(
        "--employee-id", dest="employee_id", default=default,
        help="employee ID of the person submitting the run",
    )
    parser.add_argument(
        "--name", dest="name", default=default,
        help="name of the person submitting the run",
    )
    parser.add_argument(
        "--format", dest="format", choices=["text", "json"], default=fmt_default,
        help="report output format (default: text)",
    )
    parser.add_argument(
        "--output", dest="output", default=default,
        help="also write the report to this file",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}: run data processing "
        "functions, unit tests and local score reports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {PLATFORM_VERSION}")
    add_common_options(parser, suppress=False)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    p_run = sub.add_parser("run", help="run all tests and print the score report (default)")
    add_common_options(p_run, suppress=True)

    p_test = sub.add_parser("test", help="run all unit tests and list their results")
    add_common_options(p_test, suppress=True)

    p_score = sub.add_parser("score", help="run tests and print only the score report")
    add_common_options(p_score, suppress=True)

    p_demo = sub.add_parser("demo", help="show example outputs of every processing function")
    add_common_options(p_demo, suppress=True)
    return parser


def make_user(args: argparse.Namespace) -> Optional[UserIdentity]:
    employee_id = getattr(args, "employee_id", None)
    name = getattr(args, "name", None)
    if not employee_id and not name:
        return None
    return UserIdentity(
        employee_id=(employee_id or "UNKNOWN").strip(),
        name=(name or "UNKNOWN").strip(),
    )


def write_output(path: str, content: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content + "\n")


def cmd_run(args: argparse.Namespace, fmt: str, argv: list[str]) -> int:
    start = datetime.now()
    run_id = uuid.uuid4().hex[:12]
    user = make_user(args)
    report, results = evaluate(user=user, run_id=run_id, output_format=fmt)
    end = datetime.now()
    run = ExecutionRun(
        run_id=run_id,
        start_time=start,
        end_time=end,
        command_line_args=" ".join(argv),
    )
    if fmt == "text":
        print(f"Execution run {run.run_id} started {start.isoformat(timespec='seconds')}, "
              f"finished {end.isoformat(timespec='seconds')}")
    content = render_report(report, results)
    print(content)
    if getattr(args, "output", None):
        write_output(args.output, content)
        if fmt == "text":
            print(f"Report written to {args.output}")
    failed = any(r.status in ("failed", "error") for r in results)
    return 1 if failed or not results else 0


def cmd_score(args: argparse.Namespace, fmt: str) -> int:
    user = make_user(args)
    report, _ = evaluate(user=user, run_id=uuid.uuid4().hex[:12], output_format=fmt)
    content = render_report(report, None)
    print(content)
    if getattr(args, "output", None):
        write_output(args.output, content)
    return 0


def cmd_test(args: argparse.Namespace, fmt: str) -> int:
    from scoring import run_tests

    results = run_tests()
    if not results:
        print("No tests were discovered in the tests/ directory.")
        return 1
    for r in results:
        print(f"[{r.status.upper():<7}] {r.test_id} ({r.duration_ms} ms)")
        if r.error_message and r.status in ("failed", "error"):
            for line in r.error_message.splitlines():
                print(f"    {line}")
    passed = sum(1 for r in results if r.status == "passed")
    print(f"\nTests run: {len(results)}, passed: {passed}, "
          f"not passed: {len(results) - passed}")
    if getattr(args, "output", None):
        import json

        content = json.dumps(
            [
                {
                    "testId": r.test_id,
                    "name": r.name,
                    "status": r.status,
                    "durationMs": r.duration_ms,
                    "errorMessage": r.error_message,
                }
                for r in results
            ],
            indent=2,
            ensure_ascii=False,
        )
        write_output(args.output, content)
    return 0 if passed == len(results) else 1


def cmd_demo() -> int:
    print("compare_numbers(3, 5)        =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        =", utils.compare_numbers(7, 5))
    print("filter_data([1..10], even)   =",
          utils.filter_data(range(1, 11), lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)          =", add5(10))
    print("extract_unique([1,2,1,3,2])  =", utils.extract_unique([1, 2, 1, 3, 2]))
    nested = {"a": ["x", {"b": "x"}], "c": ("x", 1)}
    print("recursive_replace(nested)    =",
          utils.recursive_replace(nested, "x", "X"))
    print("batch_map_replace(['a','b']) =",
          utils.batch_map_replace(["a", "b", "c"], {"a": "1", "b": "2"}))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "run"
    fmt = getattr(args, "format", None) or "text"

    if command == "run":
        return cmd_run(args, fmt, list(argv))
    if command == "score":
        return cmd_score(args, fmt)
    if command == "test":
        return cmd_test(args, fmt)
    if command == "demo":
        return cmd_demo()
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
