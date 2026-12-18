"""Command-line interface of the platform.

Usage examples::

    python -m src info
    python -m src test  --employee-id E001 --name "Alice"
    python -m src score --employee-id E001 --name "Alice" --output report.json
    python -m src run   --employee-id E001 --name "Alice" --min-score 60
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src import utils  # noqa: E402
from src.scoring import (  # noqa: E402
    FUNCTIONAL_MODULES,
    ScoringScript,
    UserIdentity,
    format_report,
)


@dataclass(frozen=True)
class Platform:
    """Platform metadata."""

    name: str = "Localized Data Processing and Automated Testing Platform"
    version: str = "1.0.0"
    execution_mode: str = "command-line"


@dataclass
class ExecutionRun:
    """A single execution of a CLI command."""

    command: str
    started_at: datetime

    def to_dict(self) -> Dict[str, str]:
        return {
            "command": self.command,
            "startedAt": self.started_at.isoformat(),
        }


PLATFORM = Platform()
DEFAULT_MIN_SCORE = Decimal("60")

MODULE_DESCRIPTIONS = {
    "compare_numbers": "Numeric comparator (returns -1, 0 or 1)",
    "filter_data": "Conditional filter for data lists",
    "create_adder": "Dynamic adder generator",
    "extract_unique": "Unique list extractor (order preserved)",
    "recursive_replace": "Recursive replacer for nested structures",
    "batch_map_replace": "Batch mapper and replacer",
}


def _decimal_arg(value: str) -> Decimal:
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError):
        raise argparse.ArgumentTypeError(f"invalid decimal value: {value!r}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM.name} v{PLATFORM.version}",
    )
    parser.add_argument("--version", action="version", version=PLATFORM.version)
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--employee-id", dest="employee_id", default=None,
                          help="employee ID of the submitter")
    identity.add_argument("--name", dest="name", default=None,
                          help="name of the submitter")

    scoring = argparse.ArgumentParser(add_help=False)
    scoring.add_argument("--output", dest="output", default=None,
                         help="write the JSON score report to this file")
    scoring.add_argument("--min-score", dest="min_score", type=_decimal_arg,
                         default=DEFAULT_MIN_SCORE,
                         help="minimum total score for a zero exit code (default: 60)")

    subparsers.add_parser("info", help="show platform and module information")
    subparsers.add_parser("test", parents=[identity],
                          help="run all unit tests and report module results")
    subparsers.add_parser("score", parents=[identity, scoring],
                          help="run tests and compute the local score")
    subparsers.add_parser("run", parents=[identity, scoring],
                          help="run the demo, all tests and the score report")
    return parser


def run_demo() -> None:
    """Print examples of every processing function."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 7)        =", utils.compare_numbers(3, 7))
    print("compare_numbers(7, 7)        =", utils.compare_numbers(7, 7))
    print("filter_data([1,2,3,4], even) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)          =", add5(10))
    print("extract_unique([3,1,3,2,1])  =", utils.extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "{{ENV}}", "hosts": ["{{ENV}}", "db"]}
    print("recursive_replace(config)    =",
          utils.recursive_replace(config, "{{ENV}}", "prod"))
    print("batch_map_replace(labels)    =",
          utils.batch_map_replace(["red", "blue", "green"],
                                  {"red": "R", "blue": "B"}))
    print()


def _score(args: argparse.Namespace, command: str) -> int:
    started = datetime.now()
    identity = UserIdentity(employee_id=args.employee_id, name=args.name)
    report = ScoringScript().evaluate(identity)
    print(format_report(report))

    if args.output:
        payload: Dict[str, Any] = {
            "platform": {
                "name": PLATFORM.name,
                "version": PLATFORM.version,
                "executionMode": PLATFORM.execution_mode,
            },
            "executionRun": ExecutionRun(command, started).to_dict(),
            "report": report.to_dict(),
        }
        out_path = Path(args.output)
        if out_path.parent and not out_path.parent.exists():
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        print(f"JSON report written to {out_path}")

    passed = report.total_score >= args.min_score
    print(f"Minimum required score: {args.min_score} -> "
          f"{'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def cmd_info(_: argparse.Namespace) -> int:
    print(f"{PLATFORM.name}")
    print(f"Version        : {PLATFORM.version}")
    print(f"Execution mode : {PLATFORM.execution_mode}")
    print("Functional modules:")
    for name in FUNCTIONAL_MODULES:
        print(f"  - {name}: {MODULE_DESCRIPTIONS.get(name, '')}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    identity = UserIdentity(employee_id=args.employee_id, name=args.name)
    report = ScoringScript().evaluate(identity)
    print(format_report(report))
    if report.all_passed():
        print("All unit tests passed.")
        return 0
    print("Some unit tests failed or are missing.")
    return 1


def cmd_score(args: argparse.Namespace) -> int:
    return _score(args, "score")


def cmd_run(args: argparse.Namespace) -> int:
    run_demo()
    return _score(args, "run")


COMMANDS = {
    "info": cmd_info,
    "test": cmd_test,
    "score": cmd_score,
    "run": cmd_run,
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
