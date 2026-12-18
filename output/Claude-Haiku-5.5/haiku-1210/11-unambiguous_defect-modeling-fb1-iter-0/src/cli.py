"""Command-line interface: one-click execution, tests, scoring and identity marking."""

import argparse
import json
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence, TextIO

from . import scoring
from . import utils


@dataclass
class ExecutionRun:
    run_id: str
    started_at: datetime
    finished_at: Optional[datetime]
    status: str
    employee_id: str
    name: str

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "status": self.status,
            "employee_id": self.employee_id,
            "name": self.name,
        }


def _now() -> datetime:
    return datetime.now(timezone.utc)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Run the data processing functions' unit tests and generate a local score report.",
    )
    parser.add_argument("--employee-id", default="UNKNOWN",
                        help="Employee ID used to identify this submission (default: UNKNOWN)")
    parser.add_argument("--name", default="Anonymous",
                        help="Submitter name (default: Anonymous)")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format for the score report (default: text)")
    parser.add_argument("--output", default=None,
                        help="Optional file path to archive the report")
    parser.add_argument("--demo", action="store_true",
                        help="Print sample results of every data processing function before scoring")
    return parser


def run_demo(out: TextIO = sys.stdout) -> None:
    """Print sample outputs of each data processing function."""
    print("== Demo of data processing functions ==", file=out)
    print(f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}", file=out)
    print(f"filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) = "
          f"{utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)}", file=out)
    print(f"create_adder(10)(5) = {utils.create_adder(10)(5)}", file=out)
    print(f"extract_unique([3, 1, 3, 2, 1]) = {utils.extract_unique([3, 1, 3, 2, 1])}", file=out)
    print(f"recursive_replace({{'a': [1, 'x']}}, 'x', 'y') = "
          f"{utils.recursive_replace({'a': [1, 'x']}, 'x', 'y')}", file=out)
    print(f"batch_map_replace(['cat', 'dog'], {{'cat': 'kitty'}}) = "
          f"{utils.batch_map_replace(['cat', 'dog'], {'cat': 'kitty'})}", file=out)
    print("", file=out)


def _render(run: ExecutionRun, report: scoring.ScoreReport, fmt: str) -> str:
    if fmt == "json":
        document = {
            "execution": run.to_dict(),
            "report": report.to_dict(),
        }
        return json.dumps(document, indent=2, ensure_ascii=False)
    header = [
        "Platform execution report",
        f"Run ID:      {run.run_id}",
        f"Employee ID: {run.employee_id}",
        f"Name:        {run.name}",
        f"Status:      {run.status}",
        "",
    ]
    return "\n".join(header) + scoring.render_text(report)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    employee_id = (args.employee_id or "").strip()
    name = (args.name or "").strip()
    if not employee_id:
        parser.error("--employee-id must not be empty")
    if not name:
        parser.error("--name must not be empty")

    run = ExecutionRun(
        run_id=uuid.uuid4().hex,
        started_at=_now(),
        finished_at=None,
        status="RUNNING",
        employee_id=employee_id,
        name=name,
    )

    if args.demo:
        run_demo(sys.stdout)

    report = scoring.build_score_report(output_format=args.format)
    run.finished_at = _now()
    run.status = "PASSED" if (report.tests_run > 0 and report.tests_failed == 0) else "FAILED"

    rendered = _render(run, report, args.format)
    print(rendered)

    if args.output:
        out_path = Path(args.output)
        if out_path.parent and not out_path.parent.exists():
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"Report archived to: {out_path}")

    return 0 if run.status == "PASSED" else 1
