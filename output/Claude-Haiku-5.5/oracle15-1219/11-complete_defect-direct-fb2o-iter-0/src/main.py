"""Command-line entry point for the data processing and testing platform.

Examples:
  python src/main.py run --demo --user-id E001 --name Alice
  python src/main.py run --op filter --data '[1,-2,3]' --args '{"op": ">", "value": 0}'
  python src/main.py test
  python src/main.py score --user-id E001 --name Alice
  python src/main.py all --user-id E001 --name Alice
"""

import argparse
import json
import operator
import os
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import score  # noqa: E402
import utils  # noqa: E402

OPS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


def run_op(op, data, args):
    """Execute a single named operation on the given data and arguments."""
    if op == "compare":
        if not isinstance(data, list) or len(data) != 2:
            raise ValueError("compare expects data to be a list of two numbers, e.g. [1, 2]")
        return utils.compare_numbers(data[0], data[1])
    if op == "filter":
        cmp = OPS.get(args.get("op"))
        if cmp is None:
            raise ValueError(f"filter requires args.op in {sorted(OPS)}")
        value = args.get("value")
        return utils.filter_data(data, lambda x: cmp(x, value))
    if op == "add":
        if "n" not in args:
            raise ValueError("add requires args.n")
        adder = utils.create_adder(args["n"])
        return [adder(x) for x in data]
    if op == "unique":
        return utils.extract_unique(data)
    if op == "replace":
        if "target" not in args or "replacement" not in args:
            raise ValueError("replace requires args.target and args.replacement")
        return utils.recursive_replace(data, args["target"], args["replacement"])
    if op == "map":
        if "mapping" not in args:
            raise ValueError("map requires args.mapping")
        return utils.batch_map_replace(data, args["mapping"])
    raise ValueError(f"unknown operation: {op}")


def run_demo():
    """Run a demonstration of every data processing function."""
    demos = [
        ("compare_numbers(3, 5)", lambda: utils.compare_numbers(3, 5)),
        ("filter_data([1,-2,3,-4], x>0)", lambda: utils.filter_data([1, -2, 3, -4], lambda x: x > 0)),
        ("create_adder(10)(5)", lambda: utils.create_adder(10)(5)),
        ("extract_unique([3,1,3,2,1])", lambda: utils.extract_unique([3, 1, 3, 2, 1])),
        (
            "recursive_replace(nested, 'x', 'y')",
            lambda: utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"),
        ),
        (
            "batch_map_replace(list, {'a': 'A', 'b': 'B'})",
            lambda: utils.batch_map_replace(["a", "b", "c"], {"a": "A", "b": "B"}),
        ),
    ]
    results = {}
    for label, func in demos:
        results[label] = func()
    return results


def _print_json(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _print_identity(args):
    print(f"User ID: {args.user_id}  Name: {args.name}")


def cmd_run(args):
    _print_identity(args)
    if args.demo or not args.op:
        _print_json(run_demo())
        return 0
    try:
        data = json.loads(args.data) if args.data is not None else None
        extra = json.loads(args.args) if args.args is not None else {}
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON input: {exc}", file=sys.stderr)
        return 2
    try:
        result = run_op(args.op, data, extra)
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    _print_json(result)
    return 0


def cmd_test(args):
    _print_identity(args)
    suite = score.discover_tests()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    _print_identity(args)
    report, path = score.run_scoring(args.user_id, args.name)
    print(score.format_report(report))
    if path:
        print(f"Report saved to: {path}")
    return 0


def cmd_all(args):
    _print_identity(args)
    print("--- Demo ---")
    _print_json(run_demo())
    print("--- Tests and scoring ---")
    return cmd_score(args)


def build_parser():
    ident = argparse.ArgumentParser(add_help=False)
    ident.add_argument("--user-id", default="anonymous", help="employee ID or user identifier")
    ident.add_argument("--name", default="", help="user name")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", parents=[ident], help="run data processing operations")
    p_run.add_argument("--demo", action="store_true", help="run demonstration of all functions")
    p_run.add_argument(
        "--op",
        choices=["compare", "filter", "add", "unique", "replace", "map"],
        help="operation to execute",
    )
    p_run.add_argument("--data", help="JSON-encoded input data")
    p_run.add_argument("--args", help="JSON-encoded operation arguments")
    p_run.set_defaults(func=cmd_run)

    p_test = sub.add_parser("test", parents=[ident], help="run automated unit tests")
    p_test.set_defaults(func=cmd_test)

    p_score = sub.add_parser("score", parents=[ident], help="run tests and produce a score report")
    p_score.set_defaults(func=cmd_score)

    p_all = sub.add_parser("all", parents=[ident], help="run demo, tests and scoring in one step")
    p_all.set_defaults(func=cmd_all)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
