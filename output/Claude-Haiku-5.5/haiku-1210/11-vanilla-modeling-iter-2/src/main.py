"""Command-line entry point of the Localized Data Processing Platform.

Examples:
    python src/main.py info
    python src/main.py run
    python src/main.py test
    python src/main.py score --employee-id E1001 --name "Alice"
    python src/main.py all --employee-id E1001 --name "Alice"
"""

import argparse
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402
from scoring import UserIdentity, archive_submission, format_report  # noqa: E402

PLATFORM_NAME = "Localized Data Processing Platform"
PLATFORM_VERSION = "1.0.0"


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with the sub-commands."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Employee ID used to tag the submission and archive it")
    common.add_argument("--name", dest="name", default="",
                        help="Name of the submitter (used with --employee-id)")
    common.add_argument("--archive-dir", dest="archive_dir", default=None,
                        help="Directory where submissions are archived "
                             "(default: src/submissions)")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{PLATFORM_NAME} v{PLATFORM_VERSION}",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    sub.add_parser("info", parents=[common],
                   help="Show platform information and available commands")
    sub.add_parser("run", parents=[common],
                   help="Execute all data processing functions with demo inputs")
    sub.add_parser("test", parents=[common],
                   help="Run all automated unit tests")
    sub.add_parser("score", parents=[common],
                   help="Run tests, compute the local score and archive it")
    sub.add_parser("all", parents=[common],
                   help="Run functions, tests and scoring in one go")
    return parser


def _identity_from_args(args) -> "UserIdentity | None":
    if not args.employee_id:
        if args.name:
            raise SystemExit("error: --name requires --employee-id")
        return None
    return UserIdentity(employee_id=args.employee_id.strip(), name=args.name or "")


def cmd_info(args) -> int:
    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print("Modules:")
    for name, test_file in scoring.MODULES:
        print(f"  - {name:<26} tests: tests/{test_file}")
    print("Commands:")
    print("  info   show this information")
    print("  run    execute all functions with demo inputs")
    print("  test   run all unit tests")
    print("  score  run tests, print score, archive submission")
    print("  all    run + test + score")
    return 0


def cmd_run(args) -> int:
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)        ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)        ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)        ->", utils.compare_numbers(7, 5))

    print("filter_data([1,2,3,4,5], even) ->",
          utils.filter_data([1, 2, 3, 4, 5], lambda x: x % 2 == 0))

    add10 = utils.create_adder(10)
    print("create_adder(10)(5)          ->", add10(5))

    print("extract_unique([3,1,3,2,1])  ->", utils.extract_unique([3, 1, 3, 2, 1]))

    nested = {"a": [1, {"b": 2}], "c": (2, 3)}
    print("recursive_replace(nested, 2, 'X') ->",
          utils.recursive_replace(nested, 2, "X"))

    print("batch_map_replace(['red','blue'], {'red':'R','blue':'B'}) ->",
          utils.batch_map_replace(["red", "blue"], {"red": "R", "blue": "B"}))
    return 0


def cmd_test(args) -> int:
    ok = scoring.run_all_tests()
    print("ALL TESTS PASSED" if ok else "SOME TESTS FAILED")
    return 0 if ok else 1


def cmd_score(args) -> int:
    identity = _identity_from_args(args)
    report = scoring.generate_report()
    print(format_report(report))
    if identity is not None:
        archive_dir = Path(args.archive_dir) if args.archive_dir else None
        submission = archive_submission(report, identity, archive_dir)
        print(f"Submission by {identity.employee_id} {identity.name}".rstrip())
        print(f"Archived at: {submission.archive_path}")
    else:
        print("No --employee-id given; result not archived.")
    return 0


def cmd_all(args) -> int:
    cmd_run(args)
    print()
    test_status = cmd_test(args)
    print()
    score_status = cmd_score(args)
    return test_status or score_status


COMMANDS = {
    "info": cmd_info,
    "run": cmd_run,
    "test": cmd_test,
    "score": cmd_score,
    "all": cmd_all,
}


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
