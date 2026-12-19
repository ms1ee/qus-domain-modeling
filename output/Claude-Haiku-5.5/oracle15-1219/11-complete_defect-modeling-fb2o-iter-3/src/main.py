"""Command-line entry point for the data processing and automated testing platform.

Usage:
    python src/main.py [--employee-id ID] [--name NAME] [--output-dir DIR] [command]

Commands:
    demo   Run a demonstration of every data processing function.
    test   Run all unit tests in tests/.
    score  Run tests and produce a JSON score report with a summary.
    all    Run demo, tests and scoring (default).
"""

import argparse
import datetime
import json
import os
import platform
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scorer  # noqa: E402
import utils  # noqa: E402

PROJECT_ROOT = os.path.dirname(SRC_DIR)
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "reports")


def run_demo() -> int:
    print("=== Data Processing Demo ===")
    print("compare_numbers(3, 5)                 ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)                 ->", utils.compare_numbers(5, 5))
    print("filter_data([1..6], even)             ->",
          utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)                   ->", add_ten(5))
    print("extract_unique([3,1,3,2,1])           ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'x', 'y')   ->",
          utils.recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map) ->",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def cmd_demo(args) -> int:
    return run_demo()


def cmd_test(args) -> int:
    result = scorer.run_test_suite(stream=sys.stdout, verbosity=2)
    if result is None:
        print(f"ERROR: tests directory not found: {scorer.TESTS_DIR}")
        return 1
    print()
    print(f"Ran {result.testsRun} tests: "
          f"{len(result.failures)} failure(s), {len(result.errors)} error(s), "
          f"{len(result.skipped)} skipped")
    return 0 if result.wasSuccessful() else 1


def cmd_score(args) -> int:
    identity = _identity(args)
    report, path = scorer.run_scoring(args.output_dir, identity["employeeId"], identity["name"])
    print(scorer.format_report(report))
    print()
    print(f"Score report written to: {path}")
    return 0


def cmd_all(args) -> int:
    code = run_demo()
    print()
    code_tests = cmd_test(args)
    print()
    cmd_score(args)
    return code if code_tests == 0 and code == 0 else 1


def _identity(args) -> dict:
    return {
        "employeeId": args.employee_id or "anonymous",
        "name": args.name or "anonymous",
    }


def write_submission(command: str, identity: dict, output_dir: str) -> str:
    """Archive a submission record identifying the user and the invoked command."""
    os.makedirs(output_dir, exist_ok=True)
    now = datetime.datetime.now()
    record = {
        "timestamp": now.isoformat(),
        "employeeId": identity["employeeId"],
        "name": identity["name"],
        "commandText": " ".join(sys.argv),
        "command": command,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
    }
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in identity["employeeId"])
    path = os.path.join(output_dir, f"submission_{safe_id}_{now.strftime('%Y%m%d_%H%M%S_%f')}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    return path


def _add_common(parser: argparse.ArgumentParser, suppress: bool) -> None:
    default_kwargs = {"default": argparse.SUPPRESS} if suppress else {}
    parser.add_argument("--employee-id", dest="employee_id",
                        help="Employee ID of the submitting user.", **default_kwargs)
    parser.add_argument("--name", dest="name",
                        help="Name of the submitting user.", **default_kwargs)
    parser.add_argument("--output-dir", dest="output_dir",
                        help="Directory for reports and submission records.",
                        **({"default": argparse.SUPPRESS} if suppress else {"default": DEFAULT_OUTPUT_DIR}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform.",
    )
    _add_common(parser, suppress=False)
    sub = parser.add_subparsers(dest="command", metavar="{demo,test,score,all}")

    specs = {
        "demo": ("Run the data processing demonstration.", cmd_demo),
        "test": ("Run all unit tests.", cmd_test),
        "score": ("Run tests and produce a score report.", cmd_score),
        "all": ("Run demo, tests and scoring (default).", cmd_all),
    }
    for name, (help_text, _) in specs.items():
        p = sub.add_parser(name, help=help_text, description=help_text)
        _add_common(p, suppress=True)

    parser.set_defaults(handler=cmd_all)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"
    handlers = {"demo": cmd_demo, "test": cmd_test, "score": cmd_score, "all": cmd_all}
    handler = handlers[command]

    identity = _identity(args)
    submission_path = write_submission(command, identity, args.output_dir)
    print(f"Submission recorded: {submission_path}")
    print(f"User: {identity['name']} ({identity['employeeId']})")
    print()
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
