"""Command-line interface for the data processing and testing platform.

Usage (from the project root):
    python -m src all    --employee-id E001 --name "Alice"
    python -m src demo
    python -m src test
    python -m src score  --employee-id E001 --name "Alice" --output-dir reports

Commands:
    demo   Run the demonstration of all processing functions.
    test   Run the unit tests and print the module scores.
    score  Run the unit tests and write a JSON score report.
    all    Run demo, tests and write the score report (default).

Exit code is 0 when all tests pass, 1 otherwise, 2 for usage errors.
"""
import argparse
import sys
from typing import List, Optional

import src  # noqa: F401  (sets up sys.path)
from src.platform_model import Platform, Submitter
from src.demo import run_demo
from src.scoring import build_report, print_score_table, run_tests

COMMANDS = ("all", "demo", "test", "score")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description="Localized data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command")

    for name in COMMANDS:
        sub = subparsers.add_parser(name, help=_HELP[name])
        sub.add_argument("--employee-id", default="anonymous",
                         help="Submitter employee ID (used for identity marking).")
        sub.add_argument("--name", default="anonymous",
                         help="Submitter name (used for identity marking).")
        sub.add_argument("--output-dir", default=None,
                         help="Directory for the JSON score report (default: ./reports).")
        sub.add_argument("-v", "--verbose", action="count", default=1,
                         help="Increase test output verbosity.")
    return parser


_HELP = {
    "all": "Run demo, tests and write the score report.",
    "demo": "Run the demonstration of all processing functions.",
    "test": "Run unit tests and print module scores.",
    "score": "Run unit tests and write a JSON score report.",
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    platform = Platform()
    submitter = Submitter(employee_id=args.employee_id, name=args.name)
    print(f"{platform.name} v{platform.version} [{platform.environment}]")
    print(f"Submitter: {submitter.name} (ID: {submitter.employee_id})")
    print()

    exit_code = 0

    if command in ("all", "demo"):
        run_demo()
        print()

    if command in ("all", "test", "score"):
        verbosity = max(0, min(args.verbose, 2))
        module_scores, result = run_tests(verbosity=verbosity)
        print()
        all_passed = result.wasSuccessful()
        if command in ("all", "test"):
            print_score_table(module_scores, _total(module_scores))
            print()
        if command in ("all", "score"):
            report = build_report(module_scores, submitter, args.output_dir)
            print(f"Score report written to: {report.output_path}")
            print(f"Total score: {report.total_score:.2f}")
        else:
            print(f"Tests run: {result.testsRun}, "
                  f"failures: {len(result.failures)}, errors: {len(result.errors)}")
        if command == "all":
            report = build_report(module_scores, submitter, args.output_dir)
            print(f"Score report written to: {report.output_path}")
            print(f"Total score: {report.total_score:.2f}")
        if not all_passed:
            exit_code = 1

    return exit_code


def _total(module_scores) -> float:
    if not module_scores:
        return 0.0
    return round(sum(ms.score for ms in module_scores) / len(module_scores), 2)


if __name__ == "__main__":
    sys.exit(main())
