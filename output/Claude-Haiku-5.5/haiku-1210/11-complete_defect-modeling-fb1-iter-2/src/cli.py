"""Command-line interface for the platform.

Examples:
    python -m src                                  # run tests and scoring
    python -m src --employee-id E1001 --name Alice score --output out/r.json
    python -m src process compare 3 5
    python -m src process filter --data "[1,5,9]" --op gt --value 4
    python -m src process add --n 10 --data "[1,2]"
    python -m src process unique --data "[1,1,2,3,2]"
    python -m src process replace --data '{"a":[1,"x"]}' --target '"x"' --replacement '"y"'
    python -m src process map --data '["a","b"]' --mapping '{"a":"A"}'
"""

import argparse
import json
import operator
import sys
from datetime import datetime, timezone
from typing import List, Optional

from src import scoring
from src import utils

_OPERATORS = {
    "gt": operator.gt,
    "ge": operator.ge,
    "lt": operator.lt,
    "le": operator.le,
    "eq": operator.eq,
    "ne": operator.ne,
}


def _add_identity_args(parser: argparse.ArgumentParser, suppress: bool) -> None:
    default = argparse.SUPPRESS if suppress else None
    parser.add_argument(
        "--employee-id", dest="employee_id", default=default,
        help="employee ID used as identity marker",
    )
    parser.add_argument(
        "--name", dest="name", default=default,
        help="user name used as identity marker",
    )
    parser.add_argument(
        "--output", dest="output", default=default,
        help="path of the JSON file to archive the report",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    _add_identity_args(parser, suppress=False)
    subparsers = parser.add_subparsers(dest="command")

    score_parser = subparsers.add_parser(
        "score", help="run unit tests and produce local score reports (default)"
    )
    _add_identity_args(score_parser, suppress=True)

    process_parser = subparsers.add_parser("process", help="run a data processing operation")
    operations = process_parser.add_subparsers(dest="operation", required=True)

    compare_parser = operations.add_parser("compare", help="compare two numbers")
    compare_parser.add_argument("a", help="first number")
    compare_parser.add_argument("b", help="second number")

    filter_parser = operations.add_parser("filter", help="filter a JSON list of numbers")
    filter_parser.add_argument("--data", required=True, help="JSON list")
    filter_parser.add_argument("--op", required=True, choices=sorted(_OPERATORS))
    filter_parser.add_argument("--value", required=True, help="comparison value")

    add_parser = operations.add_parser("add", help="add a number to JSON data")
    add_parser.add_argument("--n", required=True, help="number to add")
    add_parser.add_argument("--data", required=True, help="JSON list or number")

    unique_parser = operations.add_parser("unique", help="extract unique elements")
    unique_parser.add_argument("--data", required=True, help="JSON list")

    replace_parser = operations.add_parser("replace", help="recursively replace an element")
    replace_parser.add_argument("--data", required=True, help="JSON data")
    replace_parser.add_argument("--target", required=True, help="JSON value to replace")
    replace_parser.add_argument("--replacement", required=True, help="JSON replacement value")

    map_parser = operations.add_parser("map", help="batch map elements")
    map_parser.add_argument("--data", required=True, help="JSON data")
    map_parser.add_argument("--mapping", required=True, help="JSON object old -> new")

    return parser


def _to_number(text: str):
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"not a number: {text!r}")


def _load_json(text: str, label: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON for {label}: {exc}")


def _run_process(args: argparse.Namespace) -> int:
    op = args.operation
    if op == "compare":
        result = utils.compare_numbers(_to_number(args.a), _to_number(args.b))
    elif op == "filter":
        data = _load_json(args.data, "data")
        value = _to_number(args.value)
        compare = _OPERATORS[args.op]
        result = utils.filter_data(data, lambda item: compare(item, value))
    elif op == "add":
        adder = utils.create_adder(_to_number(args.n))
        data = _load_json(args.data, "data")
        if isinstance(data, list):
            result = [adder(item) for item in data]
        else:
            result = adder(data)
    elif op == "unique":
        result = utils.extract_unique(_load_json(args.data, "data"))
    elif op == "replace":
        result = utils.recursive_replace(
            _load_json(args.data, "data"),
            _load_json(args.target, "target"),
            _load_json(args.replacement, "replacement"),
        )
    elif op == "map":
        mapping = _load_json(args.mapping, "mapping")
        result = utils.batch_map_replace(_load_json(args.data, "data"), mapping)
    else:  # pragma: no cover - argparse enforces choices
        raise ValueError(f"unknown operation: {op}")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _run_score(args: argparse.Namespace, argv: List[str]) -> int:
    started = datetime.now(timezone.utc)
    employee_id = getattr(args, "employee_id", None)
    name = getattr(args, "name", None)
    output = getattr(args, "output", None)

    payload = scoring.run_scoring(employee_id=employee_id, name=name)
    exit_code = 0 if payload["allPassed"] else 1

    payload["commandExecutions"] = [
        {
            "commandLine": " ".join(["python -m src"] + argv),
            "executedAt": started.isoformat(timespec="seconds"),
            "exitCode": exit_code,
        }
    ]
    if output:
        scoring.write_json(payload, output)
        print(f"Report archived to {output}")
    return exit_code


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "process":
            return _run_process(args)
        return _run_score(args, argv)
    except (ValueError, TypeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
