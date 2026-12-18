"""Command-line interface for the platform.

Usage examples:
    python -m src test [-v]
    python -m src score --employee-id E001 --name "Alice" --format text
    python -m src run --employee-id E001 --name "Alice" --output reports/score.json
    python -m src process --op compare --a 3 --b 5
    python -m src process --op unique --data "[1, 2, 2, 3, 1]"
"""

import argparse
import json
import sys
import unittest

from . import PLATFORM_NAME, __version__
from . import scoring
from . import utils


def _run_tests(verbose=False):
    """Run the unit tests in tests/. Returns True if all tests passed."""
    suite = scoring.load_suite()
    if suite.countTestCases() == 0:
        print(f"No tests found in {scoring.TESTS_DIR}", file=sys.stderr)
        return False
    verbosity = 2 if verbose else 1
    runner = unittest.TextTestRunner(verbosity=verbosity)
    result = runner.run(suite)
    return result.wasSuccessful()


def _emit_report(report, output_format, output_path):
    print(scoring.render(report, output_format))
    if output_path:
        written = scoring.write_report(report, output_path, output_format)
        print(f"Report written to {written}")


def cmd_test(args):
    ok = _run_tests(verbose=args.verbose)
    return 0 if ok else 1


def cmd_score(args):
    report = scoring.generate_report(args.employee_id, args.name)
    _emit_report(report, args.format, args.output)
    return 0


def cmd_run(args):
    print(f"{PLATFORM_NAME} v{__version__}: running unit tests...")
    ok = _run_tests(verbose=args.verbose)
    print()
    report = scoring.generate_report(args.employee_id, args.name)
    _emit_report(report, args.format, args.output)
    return 0 if ok else 1


def _parse(text, label):
    """Parse a JSON-encoded CLI argument."""
    if text is None:
        raise ValueError(f"{label} is required for this operation")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} must be valid JSON: {exc}") from exc


def cmd_process(args):
    try:
        if args.op == "compare":
            result = utils.compare_numbers(_parse(args.a, "--a"), _parse(args.b, "--b"))
        elif args.op == "unique":
            result = utils.extract_unique(_parse(args.data, "--data"))
        elif args.op == "add":
            adder = utils.create_adder(_parse(args.n, "--n"))
            result = [adder(x) for x in _parse(args.data, "--data")]
        elif args.op == "filter":
            threshold = _parse(args.gt, "--gt")
            result = utils.filter_data(_parse(args.data, "--data"), lambda x: x > threshold)
        elif args.op == "replace":
            result = utils.recursive_replace(
                _parse(args.data, "--data"),
                _parse(args.target, "--target"),
                _parse(args.replacement, "--replacement"),
            )
        elif args.op == "map":
            result = utils.batch_map_replace(
                _parse(args.data, "--data"),
                _parse(args.mapping, "--mapping"),
            )
        else:  # pragma: no cover - argparse restricts choices
            raise ValueError(f"unknown operation: {args.op}")
    except (TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM_NAME} v{__version__}: data processing and automated testing.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_identity_options(p):
        p.add_argument("--employee-id", dest="employee_id", default=None,
                       help="Employee ID of the submitter")
        p.add_argument("--name", default=None, help="Name of the submitter")

    def add_report_options(p):
        p.add_argument("--format", choices=scoring.OUTPUT_FORMATS, default="text",
                       help="Report output format (default: text)")
        p.add_argument("--output", default=None,
                       help="Optional path to archive the report")

    p_test = sub.add_parser("test", help="Run all unit tests")
    p_test.add_argument("-v", "--verbose", action="store_true", help="Verbose test output")
    p_test.set_defaults(func=cmd_test)

    p_score = sub.add_parser("score", help="Run tests and output the score report")
    add_identity_options(p_score)
    add_report_options(p_score)
    p_score.set_defaults(func=cmd_score)

    p_run = sub.add_parser("run", help="Run tests, then output the score report")
    add_identity_options(p_run)
    add_report_options(p_run)
    p_run.add_argument("-v", "--verbose", action="store_true", help="Verbose test output")
    p_run.set_defaults(func=cmd_run)

    p_proc = sub.add_parser("process", help="Apply a data processing operation")
    p_proc.add_argument("--op", required=True,
                        choices=["compare", "unique", "add", "filter", "replace", "map"],
                        help="Operation to apply")
    p_proc.add_argument("--a", default=None, help="JSON number (compare)")
    p_proc.add_argument("--b", default=None, help="JSON number (compare)")
    p_proc.add_argument("--data", default=None, help="JSON data (list, dict or value)")
    p_proc.add_argument("--n", default=None, help="JSON number to add (add)")
    p_proc.add_argument("--gt", default=None, help="JSON threshold; keep items greater than it (filter)")
    p_proc.add_argument("--target", default=None, help="JSON value to replace (replace)")
    p_proc.add_argument("--replacement", default=None, help="JSON replacement value (replace)")
    p_proc.add_argument("--mapping", default=None, help="JSON object of old->new (map)")
    p_proc.set_defaults(func=cmd_process)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
