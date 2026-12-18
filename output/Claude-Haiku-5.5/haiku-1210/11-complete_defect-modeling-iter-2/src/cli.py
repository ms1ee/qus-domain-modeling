"""Command-line interface for the DataOps Local Toolkit.

Examples:
    python -m src.cli                       # run demo, tests and score (default: all)
    python -m src.cli --employee-id E1001 --name Alice all
    python -m src.cli test
    python -m src.cli --format json score --output reports/E1001.json
    python -m src.cli info
"""

import argparse
import datetime as _dt
import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass

from . import metadata, scoring, utils


@dataclass
class UserIdentity:
    employee_id: str
    name: str


@dataclass
class Submission:
    id: str
    submitted_at: str
    parameters: str


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description=f"{metadata.PLATFORM_NAME} v{metadata.PLATFORM_VERSION}: "
                    "local data processing and automated testing.",
    )
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="employee ID of the submitter (for archiving)")
    parser.add_argument("--name", default=None, help="name of the submitter (for archiving)")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text",
                        help="output format of the score report (default: text)")
    parser.add_argument("--output", default=None,
                        help="archive the submission and score report to this JSON file")
    parser.add_argument("--tests-dir", dest="tests_dir", default=scoring.DEFAULT_TESTS_DIR,
                        help="directory containing unit tests (default: tests/)")
    parser.add_argument("command", nargs="?", default="all", choices=[c.name for c in metadata.COMMANDS],
                        help="command to run (default: all)")
    return parser


def _build_identity(args):
    if args.employee_id is None and args.name is None:
        return None
    return UserIdentity(employee_id=args.employee_id or "", name=args.name or "")


def cmd_info():
    print(f"Platform        : {metadata.PLATFORM_NAME}")
    print(f"Version         : {metadata.PLATFORM_VERSION}")
    print(f"Target audience : {metadata.TARGET_AUDIENCE}")
    print("")
    print("Modules:")
    for module in metadata.MODULES:
        print(f"  - {module.name} ({module.category}): {module.description}")
        for op in module.operations:
            print(f"      * {op.name} [{op.operation_type}] {op.description}")
    print("")
    print("Commands:")
    for command in metadata.COMMANDS:
        print(f"  {command.name:<6} {command.syntax}")
        print(f"         {command.description}")
    return 0


def cmd_demo():
    print("Numeric comparator")
    print(f"  compare_numbers(3, 5)  -> {utils.compare_numbers(3, 5)}")
    print(f"  compare_numbers(5, 5)  -> {utils.compare_numbers(5, 5)}")
    print(f"  compare_numbers(7, 5)  -> {utils.compare_numbers(7, 5)}")

    print("Conditional filter")
    print(f"  filter_data([1..10], even) -> "
          f"{utils.filter_data(range(1, 11), lambda x: x % 2 == 0)}")

    print("Dynamic adder generator")
    add_ten = utils.create_adder(10)
    print(f"  create_adder(10)(5)    -> {add_ten(5)}")

    print("Unique list extractor")
    print(f"  extract_unique(['a','b','a','c','b']) -> "
          f"{utils.extract_unique(['a', 'b', 'a', 'c', 'b'])}")

    print("Recursive replacer")
    config = {"host": "TODO", "ports": [80, "TODO"], "nested": {"name": "TODO"}}
    print(f"  recursive_replace(config, 'TODO', 'SET') -> "
          f"{utils.recursive_replace(config, 'TODO', 'SET')}")

    print("Batch mapper & replacer")
    labels = ["red", "green", "blue"]
    print(f"  batch_map_replace(labels, {{'red': 'R', 'blue': 'B'}}) -> "
          f"{utils.batch_map_replace(labels, {'red': 'R', 'blue': 'B'})}")
    return 0


def cmd_test(results):
    if not results:
        print("No test cases were found in the tests directory.")
        return 1
    passed = sum(1 for r in results if r.passed)
    failed = [r for r in results if not r.passed]
    print(f"Ran {len(results)} test cases: {passed} passed, {len(failed)} not passed.")
    for r in failed:
        last = r.message.splitlines()[-1] if r.message else ""
        print(f"  [{r.status.upper()}] {r.id} {last}")
    return 0 if not failed else 1


def cmd_score(results, output_format, identity, submission, output_path):
    report = scoring.build_report(results, output_format=output_format)
    print(scoring.render(report))

    if output_path:
        archive = {
            "identity": asdict(identity) if identity else None,
            "submission": asdict(submission),
            "report": report.to_dict(),
        }
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(archive, fh, indent=2, ensure_ascii=False)
        print(f"Archived submission to {output_path}")

    return 0 if results and report.overall_pass_rate == 1.0 else 1


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "info":
        return cmd_info()

    identity = _build_identity(args)
    submission = Submission(
        id=uuid.uuid4().hex,
        submitted_at=_dt.datetime.now().isoformat(timespec="seconds"),
        parameters=json.dumps({
            "command": command,
            "format": args.output_format,
            "tests_dir": args.tests_dir,
        }),
    )

    print(f"{metadata.PLATFORM_NAME} v{metadata.PLATFORM_VERSION}")
    if identity:
        print(f"Submitter: {identity.name} ({identity.employee_id})")
    print(f"Submission: {submission.id}")
    print("")

    if command == "demo":
        return cmd_demo()

    if command == "test":
        results = scoring.run_test_suite(args.tests_dir)
        return cmd_test(results)

    if command == "score":
        results = scoring.run_test_suite(args.tests_dir)
        return cmd_score(results, args.output_format, identity, submission, args.output)

    # command == "all"
    cmd_demo()
    print("")
    results = scoring.run_test_suite(args.tests_dir)
    test_code = cmd_test(results)
    print("")
    score_code = cmd_score(results, args.output_format, identity, submission, args.output)
    return 0 if test_code == 0 and score_code == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
