"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src test [-v]
    python -m src score [--employee-id ID] [--name NAME] [--format text|json]
                        [--output FILE] [--archive-dir DIR] [--no-archive]
    python -m src run  [--employee-id ID] [--name NAME] [--format text|json]
                        [--output FILE] [--archive-dir DIR] [--no-archive]
    python -m src demo
"""

import argparse
import io
import os
import sys

from src import PLATFORM_NAME, PLATFORM_VERSION
from src import utils
from src.scoring import (
    ARCHIVE_DIR_NAME,
    PROJECT_ROOT,
    archive_report,
    evaluate,
    format_report,
    run_tests,
)


def _add_score_options(parser):
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID used to identify the submission")
    parser.add_argument("--name", default=None,
                        help="participant name used to identify the submission")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"],
                        default="text", help="report output format (default: text)")
    parser.add_argument("--output", default=None,
                        help="write the formatted report to this file")
    parser.add_argument("--archive-dir", dest="archive_dir", default=None,
                        help="directory for archived reports (default: archive/)")
    parser.add_argument("--no-archive", dest="no_archive", action="store_true",
                        help="do not archive the report")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="{} {}".format(PLATFORM_NAME, PLATFORM_VERSION),
    )
    parser.add_argument("--version", action="version",
                        version="{} {}".format(PLATFORM_NAME, PLATFORM_VERSION))
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_test = subparsers.add_parser("test", help="run all unit tests in tests/")
    p_test.add_argument("-v", "--verbose", action="store_true", help="verbose test output")

    p_score = subparsers.add_parser("score", help="run tests and produce a score report")
    _add_score_options(p_score)

    p_run = subparsers.add_parser("run", help="run tests, then produce a score report")
    _add_score_options(p_run)

    subparsers.add_parser("demo", help="show example results of every data processing function")
    return parser


def _validate_identity(args):
    if args.employee_id is not None and not args.employee_id.strip():
        raise ValueError("--employee-id must not be empty")
    if args.name is not None and not args.name.strip():
        raise ValueError("--name must not be empty")


def _produce_report(args):
    """Evaluate, optionally write to file and archive. Returns the report."""
    _validate_identity(args)
    report = evaluate(
        project_root=PROJECT_ROOT,
        employee_id=args.employee_id,
        name=args.name,
        output_format=args.output_format,
        stream=io.StringIO(),
    )
    text = format_report(report)
    print(text)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        print("Report written to: {}".format(args.output))

    identified = args.employee_id is not None or args.name is not None
    if not args.no_archive and (identified or args.archive_dir):
        archive_dir = args.archive_dir or os.path.join(PROJECT_ROOT, ARCHIVE_DIR_NAME)
        path = archive_report(report, archive_dir)
        print("Report archived to: {}".format(path))
    return report


def cmd_test(args):
    result, _ = run_tests(
        project_root=PROJECT_ROOT,
        stream=sys.stdout,
        verbosity=2 if args.verbose else 1,
    )
    if result.testsRun == 0:
        print("No tests found in tests/.")
    return 0 if result.wasSuccessful() else 1


def cmd_score(args):
    _produce_report(args)
    return 0


def cmd_run(args):
    report = _produce_report(args)
    print("Tests run: {}, failed: {}".format(report.tests_run, report.tests_failed))
    return 0 if report.tests_failed == 0 else 1


def cmd_demo(_args):
    print("== Numeric Comparator ==")
    print("compare_numbers(3, 5) =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) =", utils.compare_numbers(7, 5))

    print("== Conditional Filter ==")
    print("filter_data([1, 2, 3, 4], lambda x: x % 2 == 0) =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))

    print("== Dynamic Adder Generator ==")
    add_five = utils.create_adder(5)
    print("create_adder(5)(10) =", add_five(10))

    print("== Unique List Extractor ==")
    print("extract_unique(['a', 'b', 'a', 'c', 'b', 'd']) =",
          utils.extract_unique(["a", "b", "a", "c", "b", "d"]))

    print("== Recursive Replacer ==")
    template = {"host": "{{old}}", "backups": ["{{old}}", {"path": "{{old}}"}]}
    print("recursive_replace(template, '{{old}}', 'new') =",
          utils.recursive_replace(template, "{{old}}", "new"))

    print("== Batch Mapper & Replacer ==")
    print("batch_map_replace(['cat', 'dog', 'fish'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog", "fish"], {"cat": "feline", "dog": "canine"}))
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        handlers = {
            "test": cmd_test,
            "score": cmd_score,
            "run": cmd_run,
            "demo": cmd_demo,
        }
        return handlers[args.command](args)
    except (ValueError, TypeError, OSError) as exc:
        print("Error: {}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
