"""Command-line interface for the platform.

Examples:
  python -m src                                   # run tests + score, record submission
  python -m src --employee-id E001 --name Alice   # with identity marking
  python -m src test                              # run unit tests verbosely
  python -m src score --no-record                 # score only, no submission record
  python -m src process --op unique --data '[1,2,2,3]'
"""

import argparse
import datetime as _dt
import json
import os
import sys
import uuid

from . import utils
from .scoring import (
    DEFAULT_TESTS_DIR,
    PROJECT_ROOT,
    ScoringScript,
    format_report,
    run_test_suite,
)

DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")
PROCESS_OPS = ("compare", "filter", "add", "unique", "replace", "map")


def _common_parser(suppress: bool) -> argparse.ArgumentParser:
    """Shared identity/recording options.

    In subcommands the defaults are suppressed so values given before the
    subcommand are not overwritten.
    """
    default = argparse.SUPPRESS if suppress else None
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--employee-id", dest="employee_id", default=default,
                        help="employee ID of the submitter")
    parser.add_argument("--name", default=default, help="name of the submitter")
    parser.add_argument("--report-dir", dest="report_dir", default=default,
                        help=f"directory for submission records (default: {DEFAULT_REPORT_DIR})")
    parser.add_argument("--no-record", dest="no_record", action="store_true",
                        default=argparse.SUPPRESS if suppress else False,
                        help="do not write a submission record")
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
        parents=[_common_parser(suppress=False)],
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    common = [_common_parser(suppress=True)]

    sub.add_parser("all", parents=common,
                   help="run tests, score the results and record the submission (default)")
    sub.add_parser("test", parents=common, help="run unit tests with verbose output")
    sub.add_parser("score", parents=common, help="compute the score report")

    proc = sub.add_parser("process", parents=common, help="run a data processing operation")
    proc.add_argument("--op", required=True, choices=PROCESS_OPS, help="operation to run")
    proc.add_argument("--data", help="JSON data (list, dict or value)")
    proc.add_argument("--a", help="JSON number for compare")
    proc.add_argument("--b", help="JSON number for compare")
    proc.add_argument("--threshold", help="JSON number; filter keeps items greater than it")
    proc.add_argument("--n", help="JSON number for add")
    proc.add_argument("--target", help="JSON value to replace (replace)")
    proc.add_argument("--replacement", help="JSON replacement value (replace)")
    proc.add_argument("--mapping", help="JSON object of old->new values (map)")
    return parser


def _load_json(text, label):
    if text is None:
        raise ValueError(f"missing required argument: {label}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON for {label}: {exc}") from exc


def _identity(args):
    employee_id = getattr(args, "employee_id", None)
    name = getattr(args, "name", None)
    if employee_id is None and name is None:
        return None
    return {"employeeId": employee_id, "name": name}


def _safe(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in text)


def record_submission(report, args, command_line: str) -> str:
    """Write a JSON submission record and return its path."""
    now = _dt.datetime.now()
    submission_id = uuid.uuid4().hex
    identity = _identity(args)
    record = {
        "submissionId": submission_id,
        "submittedAt": now.isoformat(),
        "parameters": command_line,
        "user": identity,
        "scoreReport": report.to_dict(),
    }
    report_dir = getattr(args, "report_dir", None) or DEFAULT_REPORT_DIR
    os.makedirs(report_dir, exist_ok=True)
    who = _safe(identity["employeeId"] or identity["name"] or "anonymous") if identity else "anonymous"
    filename = f"submission_{who}_{now.strftime('%Y%m%d_%H%M%S')}_{submission_id[:8]}.json"
    path = os.path.join(report_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)
    return path


def cmd_all(args) -> int:
    report = ScoringScript().score()
    identity = _identity(args)
    if identity:
        print(f"Submitted by   : {identity['name'] or '-'} ({identity['employeeId'] or '-'})")
    print(format_report(report))
    if not getattr(args, "no_record", False):
        path = record_submission(report, args, _command_line())
        print(f"Submission saved: {path}")
    return 0 if report.modules and report.passRate == 1.0 else 1


def cmd_test(args) -> int:
    result = run_test_suite(DEFAULT_TESTS_DIR, PROJECT_ROOT, verbosity=2)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args) -> int:
    report = ScoringScript().score()
    print(format_report(report))
    if not getattr(args, "no_record", False):
        path = record_submission(report, args, _command_line())
        print(f"Submission saved: {path}")
    return 0


def cmd_process(args) -> int:
    op = args.op
    if op == "compare":
        result = utils.compare_numbers(_load_json(args.a, "--a"), _load_json(args.b, "--b"))
    elif op == "filter":
        threshold = _load_json(args.threshold, "--threshold")
        data = _load_json(args.data, "--data")
        result = utils.filter_data(data, lambda x: x > threshold)
    elif op == "add":
        n = _load_json(args.n, "--n")
        data = _load_json(args.data, "--data")
        adder = utils.create_adder(n)
        result = [adder(x) for x in data] if isinstance(data, list) else adder(data)
    elif op == "unique":
        result = utils.extract_unique(_load_json(args.data, "--data"))
    elif op == "replace":
        result = utils.recursive_replace(
            _load_json(args.data, "--data"),
            _load_json(args.target, "--target"),
            _load_json(args.replacement, "--replacement"),
        )
    else:  # map
        result = utils.batch_map_replace(
            _load_json(args.data, "--data"),
            _load_json(args.mapping, "--mapping"),
        )
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0


def _command_line() -> str:
    return " ".join(["python", "-m", "src"] + sys.argv[1:])


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    handlers = {
        "all": cmd_all,
        "test": cmd_test,
        "score": cmd_score,
        "process": cmd_process,
    }
    try:
        return handlers[command](args)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
