"""Command-line entry point of the platform.

Examples:
    python src/main.py                                  # run everything
    python src/main.py run --employee-id E001 --name Alice
    python src/main.py test
    python src/main.py score --employee-id E001
    python src/main.py demo
    python src/main.py info
"""

import argparse
import io
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
from models import ExecutionRun, Platform, UserIdentity  # noqa: E402
from scoring import (  # noqa: E402
    REPORTS_DIR,
    discover_suite,
    evaluate,
    format_report,
    is_successful,
    run_suite,
    write_report,
)

COMMANDS = {
    "run": "Run demo, unit tests and score report (default).",
    "test": "Run unit tests with verbose output.",
    "score": "Run unit tests and print the score report.",
    "demo": "Show examples of the data processing functions.",
    "info": "Show platform information.",
}


def add_identity_arguments(parser: argparse.ArgumentParser, suppress: bool) -> None:
    """Add identity options. Subparsers suppress defaults so the top-level values survive."""
    default = argparse.SUPPRESS if suppress else None
    parser.add_argument("--employee-id", dest="employee_id", default=default,
                        help="Employee ID of the submitter.")
    parser.add_argument("--name", dest="name", default=default,
                        help="Name of the submitter.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    add_identity_arguments(parser, suppress=False)
    subparsers = parser.add_subparsers(dest="command")
    for name, help_text in COMMANDS.items():
        sub = subparsers.add_parser(name, help=help_text)
        add_identity_arguments(sub, suppress=True)
    return parser


def build_identity(args) -> UserIdentity:
    return UserIdentity(
        employee_id=getattr(args, "employee_id", None) or "",
        name=getattr(args, "name", None) or "",
    )


def run_demo(out=sys.stdout) -> None:
    """Print examples of every data processing function."""
    add_five = utils.create_adder(5)
    is_even = lambda x: x % 2 == 0  # noqa: E731
    examples = [
        ("compare_numbers(3, 5)", utils.compare_numbers(3, 5)),
        ("compare_numbers(2.5, 2.5)", utils.compare_numbers(2.5, 2.5)),
        ("compare_numbers(9, 1)", utils.compare_numbers(9, 1)),
        ("filter_data([1, 2, 3, 4], is_even)", utils.filter_data([1, 2, 3, 4], is_even)),
        ("create_adder(5)(10)", add_five(10)),
        ("extract_unique(['a', 'b', 'a', 'c'])", utils.extract_unique(["a", "b", "a", "c"])),
        ("recursive_replace({'k': [1, 2, 1]}, 1, 9)",
         utils.recursive_replace({"k": [1, 2, 1]}, 1, 9)),
        ("batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})",
         utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"})),
    ]
    print("Data processing demo", file=out)
    print("-" * 60, file=out)
    for label, value in examples:
        print(f"{label} -> {value!r}", file=out)


def cmd_demo(args) -> int:
    run_demo()
    return 0


def cmd_info(args) -> int:
    platform = Platform.default()
    print(f"Name       : {platform.name}")
    print(f"Version    : {platform.version}")
    print(f"Description: {platform.description}")
    for module in platform.modules:
        print(f"Module     : {module.name} - {module.description}")
        for fn in module.functions:
            print(f"  - {fn}")
    return 0


def cmd_test(args) -> int:
    suite = discover_suite()
    if suite is None:
        print("No tests directory found.", file=sys.stderr)
        return 1
    result = run_suite(suite, verbosity=2, stream=sys.stdout)
    return 0 if is_successful(result) else 1


def _evaluate_and_report(args, command: str, show_report: bool) -> int:
    identity = build_identity(args)
    run = ExecutionRun(command=command, identity=identity)
    report, result = evaluate(identity=identity, stream=io.StringIO())
    ok = is_successful(result)
    run.finish("passed" if ok else "failed")
    if show_report:
        print(format_report(report))
    path = write_report(report, run, REPORTS_DIR)
    print(f"Report saved to: {path}")
    return 0 if ok else 1


def cmd_score(args) -> int:
    return _evaluate_and_report(args, "score", show_report=True)


def cmd_run(args) -> int:
    identity = build_identity(args)
    print(f"Submitter: {identity.name or '-'} (ID: {identity.employee_id or '-'})")
    print()
    run_demo()
    print()
    print("Running unit tests and scoring...")
    return _evaluate_and_report(args, "run", show_report=True)


HANDLERS = {
    None: cmd_run,
    "run": cmd_run,
    "test": cmd_test,
    "score": cmd_score,
    "demo": cmd_demo,
    "info": cmd_info,
}


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = HANDLERS.get(args.command, cmd_run)
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
