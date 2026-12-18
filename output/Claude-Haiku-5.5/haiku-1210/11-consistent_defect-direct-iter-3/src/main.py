"""Command-line entry point for the data processing and testing platform.

Examples:
  python src/main.py compare 3 5
  python src/main.py unique '[1, 2, 2, 3]'
  python src/main.py replace '{"a": [1, 2, 1]}' 1 9
  python src/main.py map '["x", "y"]' '{"x": "X"}'
  python src/main.py add 10 5
  python src/main.py filter '[1, 5, 9]' --op gt --value 4
  python src/main.py test --user-id E001 --name Alice
  python src/main.py score --user-id E001 --name Alice --output reports/score.json
"""

import argparse
import json
import operator
import os
import sys
import unittest

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import utils  # noqa: E402
import scoring  # noqa: E402

PROJECT_ROOT = os.path.dirname(_THIS_DIR)
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

COMPARE_OPS = {
    "gt": operator.gt,
    "ge": operator.ge,
    "lt": operator.lt,
    "le": operator.le,
    "eq": operator.eq,
    "ne": operator.ne,
}


def _print_identity(args):
    if getattr(args, "user_id", None) or getattr(args, "name", None):
        print(f"[user_id={args.user_id or '-'} name={args.name or '-'}]")


def _parse_json(text, label):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON for {label}: {exc}")


def cmd_compare(args):
    print(utils.compare_numbers(args.a, args.b))
    return 0


def cmd_unique(args):
    print(json.dumps(utils.extract_unique(_parse_json(args.data, "data")), ensure_ascii=False))
    return 0


def cmd_replace(args):
    data = _parse_json(args.data, "data")
    target = _parse_json(args.target, "target")
    replacement = _parse_json(args.replacement, "replacement")
    print(json.dumps(utils.recursive_replace(data, target, replacement), ensure_ascii=False))
    return 0


def cmd_map(args):
    data = _parse_json(args.data, "data")
    mapping = _parse_json(args.mapping, "mapping")
    print(json.dumps(utils.batch_map_replace(data, mapping), ensure_ascii=False))
    return 0


def cmd_add(args):
    adder = utils.create_adder(args.n)
    print(adder(args.x))
    return 0


def cmd_filter(args):
    data = _parse_json(args.data, "data")
    op = COMPARE_OPS[args.op]
    value = args.value
    result = utils.filter_data(data, lambda item: op(item, value))
    print(json.dumps(result, ensure_ascii=False))
    return 0


def cmd_test(args):
    _print_identity(args)
    suite = unittest.TestLoader().discover(start_dir=TESTS_DIR)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    _print_identity(args)
    report = scoring.build_report(TESTS_DIR, user_id=args.user_id, user_name=args.name)
    print(scoring.format_report(report))
    if args.output:
        scoring.save_report(report, args.output)
        print(f"Report saved to {args.output}")
    return 0


def build_parser():
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--user-id", dest="user_id", help="Employee ID or other identifier")
    identity.add_argument("--name", help="User name")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("compare", help="Compare two numbers (-1/0/1)", parents=[identity])
    p.add_argument("a", type=float)
    p.add_argument("b", type=float)
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("unique", help="Extract elements occurring exactly once", parents=[identity])
    p.add_argument("data", help="JSON list")
    p.set_defaults(func=cmd_unique)

    p = sub.add_parser("replace", help="Recursively replace an element", parents=[identity])
    p.add_argument("data", help="JSON value (list/dict/scalar)")
    p.add_argument("target", help="JSON value to replace")
    p.add_argument("replacement", help="JSON replacement value")
    p.set_defaults(func=cmd_replace)

    p = sub.add_parser("map", help="Batch map elements using a JSON mapping", parents=[identity])
    p.add_argument("data", help="JSON value (list/dict/scalar)")
    p.add_argument("mapping", help="JSON object of old -> new")
    p.set_defaults(func=cmd_map)

    p = sub.add_parser("add", help="Create an adder with n and apply it to x", parents=[identity])
    p.add_argument("n", type=float)
    p.add_argument("x", type=float)
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("filter", help="Filter a JSON list by a comparison", parents=[identity])
    p.add_argument("data", help="JSON list")
    p.add_argument("--op", choices=sorted(COMPARE_OPS), required=True)
    p.add_argument("--value", type=float, required=True)
    p.set_defaults(func=cmd_filter)

    p = sub.add_parser("test", help="Run all unit tests", parents=[identity])
    p.set_defaults(func=cmd_test)

    p = sub.add_parser("score", help="Run tests and output scores", parents=[identity])
    p.add_argument("--output", help="Path to save JSON report")
    p.set_defaults(func=cmd_score)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (TypeError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
