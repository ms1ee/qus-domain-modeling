"""Command-line interface for the platform.

Usage examples:
    python -m src demo
    python -m src test -v
    python -m src score --employee-id E1001 --name "Alice"
    python -m src all --employee-id E1001 --name "Alice"
"""

import argparse
import sys
import uuid
from datetime import datetime
from pathlib import Path

from src import PLATFORM_NAME, PLATFORM_VERSION
from src import scoring
from src import utils
from src.models import Platform, Submission, User

PLATFORM = Platform(name=PLATFORM_NAME, version=PLATFORM_VERSION)


def _add_identity_options(parser):
    parser.add_argument("--employee-id", default=None, help="Employee ID for result archiving")
    parser.add_argument("--name", default=None, help="Participant name for result archiving")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src",
        description=f"{PLATFORM.name} - local data processing and automated testing platform.",
    )
    parser.add_argument("--version", action="version",
                        version=f"{PLATFORM.name} {PLATFORM.version}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p_demo = sub.add_parser("demo", help="run every data processing function with sample data")
    p_demo.set_defaults(handler=cmd_demo)

    p_test = sub.add_parser("test", help="run all unit tests")
    p_test.add_argument("-v", "--verbose", action="store_true", help="verbose test output")
    p_test.set_defaults(handler=cmd_test)

    p_score = sub.add_parser("score", help="run tests and produce a local score report")
    _add_identity_options(p_score)
    p_score.add_argument("--output", default=None, help="path of the JSON report to write")
    p_score.set_defaults(handler=cmd_score)

    p_all = sub.add_parser("all", help="run demo, tests and scoring in one go")
    _add_identity_options(p_all)
    p_all.add_argument("-v", "--verbose", action="store_true", help="verbose test output")
    p_all.add_argument("--output", default=None, help="path of the JSON report to write")
    p_all.set_defaults(handler=cmd_all)

    return parser


def _make_user(args):
    if args.employee_id or args.name:
        return User(employeeId=args.employee_id or "", name=args.name or "")
    return None


def _make_submission(user):
    return Submission(submissionId=uuid.uuid4().hex, submittedAt=datetime.now(), user=user)


def cmd_demo(args):
    print("Data processing demo")
    print("-" * 40)
    print("compare_numbers(3, 5)            =", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            =", utils.compare_numbers(5, 5))
    print("filter_data([1,2,3,4], even)     =",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(10)(5)              =", utils.create_adder(10)(5))
    print("extract_unique([3,1,3,2,1])      =", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'x', 'y') =",
          utils.recursive_replace({"a": ["x", {"b": "x"}], "c": "z"}, "x", "y"))
    print("batch_map_replace(['cat','dog'], map) =",
          utils.batch_map_replace(["cat", "dog", "bird"], {"cat": "kitty", "dog": "puppy"}))
    return 0


def cmd_test(args):
    print(f"Running unit tests ({PLATFORM.name} {PLATFORM.version})")
    result = scoring.run_tests(verbosity=2 if args.verbose else 1)
    return 0 if result.wasSuccessful() else 1


def _score(args):
    user = _make_user(args)
    submission = _make_submission(user)
    report = scoring.generate_score_report(user=user, submission_id=submission.submissionId)
    print(scoring.format_report(report))
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        import json
        path.write_text(json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
                        encoding="utf-8")
    else:
        path = scoring.save_report(report)
    print(f"Report saved to: {path}")
    return 0


def cmd_score(args):
    return _score(args)


def cmd_all(args):
    cmd_demo(args)
    print()
    test_code = cmd_test(args)
    print()
    score_code = _score(args)
    return 0 if test_code == 0 and score_code == 0 else 1


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
