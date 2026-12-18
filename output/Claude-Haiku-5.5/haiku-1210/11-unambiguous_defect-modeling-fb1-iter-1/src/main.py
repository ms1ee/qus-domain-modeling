"""Command-line entry point of the data processing and testing platform.

Usage examples:
    python -m src.main --employee-id E001 --name Alice run
    python -m src.main test
    python -m src.main score --output reports/score.json
    python -m src.main demo
    python -m src.main info
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

try:
    from src import utils as data_utils
    from src import scoring
except ImportError:  # executed directly as `python src/main.py`
    import utils as data_utils
    import scoring


@dataclass
class Platform:
    name: str
    version: str
    target_users: str


@dataclass
class UserIdentity:
    employee_id: Optional[str]
    name: Optional[str]

    def to_dict(self):
        return {"employee_id": self.employee_id, "name": self.name}

    def __str__(self):
        parts = []
        if self.employee_id:
            parts.append(f"employee_id={self.employee_id}")
        if self.name:
            parts.append(f"name={self.name}")
        return ", ".join(parts) if parts else "anonymous"


@dataclass
class Execution:
    executed_at: datetime
    command_line: str
    identity: Optional[UserIdentity]

    def to_dict(self):
        return {
            "executed_at": self.executed_at.isoformat(),
            "command_line": self.command_line,
            "identity": self.identity.to_dict() if self.identity else None,
        }


PLATFORM = Platform(
    name="Localized Data Processing and Automated Testing Platform",
    version="1.0.0",
    target_users="Data engineering and business analytics teams",
)


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID of the submitter (archived with results)")
    parser.add_argument("--name", dest="name", default=None,
                        help="name of the submitter (archived with results)")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    p_run = sub.add_parser("run", help="run all unit tests and produce a score report (default)")
    p_run.add_argument("--output", default=None, help="path of a JSON file to archive the report")

    sub.add_parser("test", help="run all unit tests only")

    p_score = sub.add_parser("score", help="compute the score report without printing test output")
    p_score.add_argument("--output", default=None, help="path of a JSON file to archive the report")

    sub.add_parser("demo", help="demonstrate every data processing function")
    sub.add_parser("info", help="show platform information and available functions")
    return parser


def _print_header(execution: Execution):
    print(f"{PLATFORM.name} v{PLATFORM.version}")
    print(f"Target users: {PLATFORM.target_users}")
    identity = execution.identity if execution.identity else "anonymous"
    print(f"Submitted by: {identity}")
    print(f"Executed at: {execution.executed_at.isoformat(timespec='seconds')}")
    print("-" * 60)


def _archive(path, execution, report=None):
    extra = {
        "platform": {"name": PLATFORM.name, "version": PLATFORM.version},
        "execution": execution.to_dict(),
    }
    written = scoring.write_report_json(report, path, extra) if report is not None else None
    if written is None:
        import json
        import os
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(extra, fh, indent=2, ensure_ascii=False, default=str)
    print(f"Report archived to: {path}")


def _cmd_run(args, execution):
    print("Running unit tests...")
    tests_ok = scoring.run_all_tests(verbosity=1)
    print()
    report = scoring.ScoringScript().evaluate()
    scoring.print_report(report)
    if args.output:
        _archive(args.output, execution, report)
    return 0 if tests_ok and report.total_score == 100 else 1


def _cmd_test(args, execution):
    return 0 if scoring.run_all_tests(verbosity=2) else 1


def _cmd_score(args, execution):
    report = scoring.ScoringScript().evaluate()
    scoring.print_report(report)
    if args.output:
        _archive(args.output, execution, report)
    return 0


def _cmd_demo(args, execution):
    print("compare_numbers(3, 5)   ->", data_utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)   ->", data_utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)   ->", data_utils.compare_numbers(7, 5))

    records = [{"id": 1, "level": "ERROR"}, {"id": 2, "level": "INFO"}, {"id": 3, "level": "ERROR"}]
    errors = data_utils.filter_data(records, lambda r: r["level"] == "ERROR")
    print("filter_data(ERROR logs) ->", errors)

    add_ten = data_utils.create_adder(10)
    print("create_adder(10)(5)     ->", add_ten(5))

    print("extract_unique([3,1,3,2,1]) ->", data_utils.extract_unique([3, 1, 3, 2, 1]))

    template = {"host": "${HOST}", "paths": ["${HOST}/a", {"nested": "${HOST}"}]}
    print("recursive_replace(template) ->",
          data_utils.recursive_replace(template, "${HOST}", "db01.local"))

    mapping = {"NY": "New York", "CA": "California"}
    print("batch_map_replace(['NY','CA','TX']) ->",
          data_utils.batch_map_replace(["NY", "CA", "TX"], mapping))
    return 0


def _cmd_info(args, execution):
    print(f"Name: {PLATFORM.name}")
    print(f"Version: {PLATFORM.version}")
    print(f"Target users: {PLATFORM.target_users}")
    print("Processing modules and functions:")
    for name in scoring.MODULE_NAMES:
        print(f"  - {name}")
    print("Documentation: src/README.md")
    return 0


_HANDLERS = {
    "run": _cmd_run,
    "test": _cmd_test,
    "score": _cmd_score,
    "demo": _cmd_demo,
    "info": _cmd_info,
}


def main(argv=None):
    raw_args = list(sys.argv[1:] if argv is None else argv)
    parser = _build_parser()
    args = parser.parse_args(raw_args)

    identity = None
    if args.employee_id or args.name:
        identity = UserIdentity(args.employee_id, args.name)

    command = args.command or "run"
    execution = Execution(
        executed_at=datetime.now(),
        command_line=" ".join(["dataplatform"] + raw_args),
        identity=identity,
    )
    _print_header(execution)
    if command != "info" and command != "demo" and identity is None:
        pass  # identity is optional; results are simply archived as anonymous
    handler = _HANDLERS[command]
    return handler(args, execution)


if __name__ == "__main__":
    sys.exit(main())
