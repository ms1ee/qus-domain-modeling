"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py --user-id E001 --name Alice compare 3 7
    python src/main.py filter-positive
    python src/main.py unique '[1, 2, 2, 3, 1]'
    python src/main.py adder 5 10
    python src/main.py replace '{"a": [1, 2, {"b": 1}]}' 1 99
    python src/main.py map '["x", "y"]' '{"x": "X"}'
    python src/main.py test --output reports/score.json
"""

import argparse
import json
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
import scoring  # noqa: E402


def _parse_number(text):
    try:
        return int(text)
    except ValueError:
        return float(text)


def _parse_json(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError("invalid JSON: {}".format(exc))


def _print_identity(args):
    print("User ID: {}  Name: {}".format(args.user_id or "anonymous",
                                         args.name or "anonymous"))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", default=None,
                        help="Employee ID or user identifier for result archiving")
    parser.add_argument("--name", default=None, help="User display name")

    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("compare", help="Compare two numbers, prints -1/0/1")
    p.add_argument("a", type=_parse_number)
    p.add_argument("b", type=_parse_number)

    sub.add_parser("filter-positive",
                   help="Filter positive numbers from a JSON list read from stdin")

    p = sub.add_parser("unique", help="Extract unique elements from a JSON list")
    p.add_argument("data", type=_parse_json)

    p = sub.add_parser("adder", help="Create an adder and apply it to x")
    p.add_argument("n", type=_parse_number)
    p.add_argument("x", type=_parse_number)

    p = sub.add_parser("replace", help="Recursively replace target with replacement")
    p.add_argument("data", type=_parse_json)
    p.add_argument("target", type=_parse_json)
    p.add_argument("replacement", type=_parse_json)

    p = sub.add_parser("map", help="Batch map values using a JSON mapping")
    p.add_argument("data", type=_parse_json)
    p.add_argument("mapping", type=_parse_json)

    p = sub.add_parser("test", help="Run unit tests and produce a local score")
    p.add_argument("--output", default=None, help="Path to save the JSON score report")
    p.add_argument("--tests-dir", default=scoring.TESTS_DIR)

    return parser


def _run_filter_positive():
    raw = sys.stdin.read().strip()
    data = json.loads(raw) if raw else []
    result = filter_data(data, lambda v: isinstance(v, (int, float)) and v > 0)
    print(json.dumps(result))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "test":
        report = scoring.run_scoring(args.user_id, args.name, args.output, args.tests_dir)
        return 0 if report["total_score"] == 100.0 else 1

    _print_identity(args)

    if args.command == "compare":
        try:
            print(compare_numbers(args.a, args.b))
        except (TypeError, ValueError) as exc:
            print("Error: {}".format(exc), file=sys.stderr)
            return 2
        return 0

    if args.command == "filter-positive":
        return _run_filter_positive()

    if args.command == "unique":
        print(json.dumps(extract_unique(args.data)))
        return 0

    if args.command == "adder":
        try:
            adder = create_adder(args.n)
        except TypeError as exc:
            print("Error: {}".format(exc), file=sys.stderr)
            return 2
        print(adder(args.x))
        return 0

    if args.command == "replace":
        print(json.dumps(recursive_replace(args.data, args.target, args.replacement)))
        return 0

    if args.command == "map":
        try:
            result = batch_map_replace(args.data, args.mapping)
        except TypeError as exc:
            print("Error: {}".format(exc), file=sys.stderr)
            return 2
        print(json.dumps(result))
        return 0

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
