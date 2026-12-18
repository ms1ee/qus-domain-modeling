"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py run --employee-id E001 --name "Alice" --format text
    python src/main.py run --format json --output reports/score.json
    python src/main.py process --op compare --a 3 --b 5
    python src/main.py process --op filter --data "[1, 5, 9]" --condition gt:4
    python src/main.py process --op adder --n 10 --data "[1, 2]"
    python src/main.py process --op unique --data "[1, 1, 2, 3, 2]"
    python src/main.py process --op replace --data "[1, [2, 1]]" --target 1 --replacement 0
    python src/main.py process --op map --data "[\"a\", \"b\"]" --mapping "{\"a\": \"x\"}"
"""

import argparse
import json
import operator
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402

_MISSING = object()

_CONDITION_OPS = {
    "gt": operator.gt,
    "ge": operator.ge,
    "lt": operator.lt,
    "le": operator.le,
    "eq": operator.eq,
    "ne": operator.ne,
}


def _parse_number(raw):
    try:
        return int(raw)
    except ValueError:
        return float(raw)


def _parse_condition(expr):
    """Parse a named condition such as 'gt:5' or 'truthy' into a callable."""
    if expr == "truthy":
        return lambda x: bool(x)
    if ":" not in expr:
        raise ValueError("condition must be 'truthy' or '<op>:<number>' with op in {}".format(
            ", ".join(sorted(_CONDITION_OPS))))
    op_name, raw_value = expr.split(":", 1)
    if op_name not in _CONDITION_OPS:
        raise ValueError("unknown condition operator: {}".format(op_name))
    value = _parse_number(raw_value)
    op = _CONDITION_OPS[op_name]
    return lambda x: op(x, value)


def _run_operation(args):
    op = args.op
    if op == "compare":
        if args.a is None or args.b is None:
            raise ValueError("compare requires --a and --b")
        return utils.compare_numbers(args.a, args.b)

    if op == "filter":
        if args.condition is None:
            raise ValueError("filter requires --condition")
        return utils.filter_data(args.data, _parse_condition(args.condition))

    if op == "adder":
        if args.n is None:
            raise ValueError("adder requires --n")
        adder = utils.create_adder(args.n)
        if isinstance(args.data, list):
            return [adder(x) for x in args.data]
        return adder(args.data)

    if op == "unique":
        return utils.extract_unique(args.data)

    if op == "replace":
        if args.target is _MISSING or args.replacement is _MISSING:
            raise ValueError("replace requires --target and --replacement")
        return utils.recursive_replace(args.data, args.target, args.replacement)

    if op == "map":
        if args.mapping is None:
            raise ValueError("map requires --mapping")
        return utils.batch_map_replace(args.data, args.mapping)

    raise ValueError("unknown operation: {}".format(op))


def _cmd_run(args):
    report = scoring.run_scoring(employee_id=args.employee_id, name=args.name, fmt=args.format)
    print(scoring.render_report(report, args.format))
    if args.output:
        scoring.save_report(report, args.output, args.format)
        print("Report saved to: {}".format(args.output))
    all_passed = report["unitTests"] and report["passRate"] == 1.0
    return 0 if all_passed else 1


def _cmd_process(args):
    try:
        result = _run_operation(args)
    except (TypeError, ValueError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 2

    if args.employee_id or args.name:
        payload = {
            "submitter": {"employeeId": args.employee_id, "name": args.name},
            "operation": args.op,
            "result": result,
        }
    else:
        payload = result
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Localized data processing and automated testing platform.")
    subparsers = parser.add_subparsers(dest="command")

    run_p = subparsers.add_parser(
        "run", help="Run all unit tests and produce the local score report.")
    run_p.add_argument("--employee-id", dest="employee_id", default=None,
                       help="Submitter employee ID for identity marking.")
    run_p.add_argument("--name", default=None, help="Submitter name.")
    run_p.add_argument("--format", choices=scoring.SUPPORTED_FORMATS, default="text",
                       help="Report output format (default: text).")
    run_p.add_argument("--output", default=None,
                       help="Optional path to save the report.")
    run_p.set_defaults(func=_cmd_run)

    proc_p = subparsers.add_parser(
        "process", help="Execute a data processing operation on CLI inputs.")
    proc_p.add_argument("--op", required=True,
                        choices=["compare", "filter", "adder", "unique", "replace", "map"],
                        help="Operation to execute.")
    proc_p.add_argument("--a", type=_parse_number, default=None, help="First number (compare).")
    proc_p.add_argument("--b", type=_parse_number, default=None, help="Second number (compare).")
    proc_p.add_argument("--n", type=_parse_number, default=None, help="Addend (adder).")
    proc_p.add_argument("--data", type=json.loads, default="[]",
                        help="JSON data input (default: []).")
    proc_p.add_argument("--condition", default=None,
                        help="Named condition: 'truthy' or '<gt|ge|lt|le|eq|ne>:<number>'.")
    proc_p.add_argument("--target", type=json.loads, default=_MISSING,
                        help="JSON target value (replace).")
    proc_p.add_argument("--replacement", type=json.loads, default=_MISSING,
                        help="JSON replacement value (replace).")
    proc_p.add_argument("--mapping", type=json.loads, default=None,
                        help="JSON object or list of [old, new] pairs (map).")
    proc_p.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Submitter employee ID for identity marking.")
    proc_p.add_argument("--name", default=None, help="Submitter name.")
    proc_p.set_defaults(func=_cmd_process)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
