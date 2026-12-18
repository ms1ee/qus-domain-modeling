"""Command-line interface for the platform.

Usage:
    python -m src                       # same as 'all'
    python -m src demo                  # run function demonstrations
    python -m src test                  # run unit tests
    python -m src score                 # run tests, print and archive score
    python -m src all                   # demo + tests + score
Options (before or after the subcommand):
    --employee-id ID  --name NAME  --output-dir DIR
"""

import argparse
import datetime as _dt
import json
import os
import uuid
from dataclasses import asdict

from src import utils
from src import scoring
from src.platform_info import (
    COMMAND_NAME,
    CommandLineInterface,
    MODULE_DESCRIPTIONS,
    Platform,
    PLATFORM_VERSION,
    UserIdentity,
)

DEFAULT_OUTPUT_DIR = os.path.join(scoring.PROJECT_ROOT, "results")
COMMANDS = ("demo", "test", "score", "all")


def build_parser():
    # Options shared by the top-level parser and each subcommand.
    # Subcommand copies use SUPPRESS so they do not overwrite top-level values.
    top = argparse.ArgumentParser(add_help=True)
    top.add_argument("--employee-id", default=None, help="employee ID of the submitter")
    top.add_argument("--name", default=None, help="name of the submitter")
    top.add_argument("--output-dir", default=None,
                     help="directory for archived submission records")
    top.add_argument("--version", action="version",
                     version="%(prog)s " + PLATFORM_VERSION)
    top.set_defaults(command="all")

    sub_common = argparse.ArgumentParser(add_help=False)
    sub_common.add_argument("--employee-id", default=argparse.SUPPRESS)
    sub_common.add_argument("--name", default=argparse.SUPPRESS)
    sub_common.add_argument("--output-dir", default=argparse.SUPPRESS)

    subparsers = top.add_subparsers(dest="command", metavar="COMMAND")
    help_text = {
        "demo": "run demonstrations of every data processing function",
        "test": "run all unit tests",
        "score": "run tests, print the score report and archive it",
        "all": "run demo, tests and scoring in one step (default)",
    }
    for cmd in COMMANDS:
        subparsers.add_parser(cmd, parents=[sub_common], help=help_text[cmd])
    return top


def run_demo(out):
    out.write("Data processing demo\n")
    out.write("-" * 40 + "\n")
    out.write("compare_numbers(3, 5)         = {}\n".format(utils.compare_numbers(3, 5)))
    out.write("compare_numbers(5, 5)         = {}\n".format(utils.compare_numbers(5, 5)))
    out.write("compare_numbers(7, 5)         = {}\n".format(utils.compare_numbers(7, 5)))
    out.write("filter_data([1,2,3,4], even?) = {}\n".format(
        utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0)))
    add10 = utils.create_adder(10)
    out.write("create_adder(10)(5)           = {}\n".format(add10(5)))
    out.write("extract_unique(['a','b','a','c']) = {}\n".format(
        utils.extract_unique(["a", "b", "a", "c"])))
    out.write("recursive_replace({{'k': [1, 2, {{'x': 1}}]}}, 1, 'one') = {}\n".format(
        utils.recursive_replace({"k": [1, 2, {"x": 1}]}, 1, "one")))
    out.write("batch_map_replace(['cat','dog'], {'cat':'feline','dog':'canine'}) = {}\n".format(
        utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"})))
    out.write("\nModules:\n")
    for name, desc in MODULE_DESCRIPTIONS.items():
        out.write("  {}: {}\n".format(name, desc))
    out.write("\n")


def archive_submission(output_dir, identity, results, report):
    """Write a JSON archive of this submission and return its path."""
    os.makedirs(output_dir, exist_ok=True)
    submission_id = uuid.uuid4().hex
    record = {
        "submissionId": submission_id,
        "submittedAt": _dt.datetime.now().isoformat(timespec="seconds"),
        "userIdentity": asdict(identity),
        "commandLineInterface": asdict(CommandLineInterface()),
        "platform": asdict(Platform()),
        "scoreReport": {
            "passRatesByModule": report.passRatesByModule,
            "totalScore": report.totalScore,
            "generatedAt": report.generatedAt.isoformat(timespec="seconds"),
            "testCount": report.testCount,
            "passedCount": report.passedCount,
        },
        "testCases": [asdict(r) for r in results],
    }
    path = os.path.join(output_dir, "submission_{}.json".format(submission_id))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)
    return path


def _print_identity(identity, out):
    out.write("Submitter: {} (employee ID: {})\n".format(identity.name, identity.employeeId))


def run_tests_command(out):
    results = scoring.run_tests()
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        out.write("[{}] {}\n".format(status, r.testId))
    if not results:
        out.write("No test cases found.\n")
    passed = sum(1 for r in results if r.passed)
    out.write("Tests passed: {}/{}\n".format(passed, len(results)))
    return results, passed == len(results)


def score_command(identity, output_dir, out):
    results, report = scoring.evaluate()
    out.write(scoring.format_report(report, results) + "\n")
    path = archive_submission(output_dir, identity, results, report)
    out.write("Archived submission: {}\n".format(path))
    return results, report


def main(argv=None, out=None):
    import sys

    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)
    command = getattr(args, "command", None) or "all"

    identity = UserIdentity(
        employeeId=getattr(args, "employee_id", None) or "unknown",
        name=getattr(args, "name", None) or "unknown",
    )
    output_dir = getattr(args, "output_dir", None) or DEFAULT_OUTPUT_DIR

    out.write("{} v{}\n".format(COMMAND_NAME, PLATFORM_VERSION))
    _print_identity(identity, out)

    if command == "demo":
        run_demo(out)
        return 0

    if command == "test":
        _, all_passed = run_tests_command(out)
        return 0 if all_passed else 1

    if command == "score":
        score_command(identity, output_dir, out)
        return 0

    # command == "all"
    run_demo(out)
    _, all_passed = run_tests_command(out)
    out.write("\n")
    score_command(identity, output_dir, out)
    return 0 if all_passed else 1
