"""Command-line entry point.

Usage (from project root):
    python -m src.cli test [--user-id ID] [--user-name NAME]
    python -m src.cli score [--user-id ID] [--user-name NAME] [--output FILE]
"""

import argparse
import datetime
import json
import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_SRC_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import scoring  # noqa: E402


def _build_parser():
    parser = argparse.ArgumentParser(prog="dataplatform",
                                     description="Data processing and automated testing platform")
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID for result identity marking")
    parser.add_argument("--user-name", dest="user_name", default=None,
                        help="Name for result identity marking")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("test", help="Run all unit tests and print the score report")

    score_p = sub.add_parser("score", help="Run tests, print report and archive JSON result")
    score_p.add_argument("--output", default=None,
                         help="Path of JSON result file (default: reports/score_<id>_<timestamp>.json)")
    return parser


def _run(args, write_json):
    tests_dir = os.path.join(_ROOT_DIR, "tests")
    if not os.path.isdir(tests_dir):
        print(f"Error: tests directory not found: {tests_dir}", file=sys.stderr)
        return 2

    result, suite = scoring.run_tests(tests_dir, verbosity=1)
    scores = scoring.compute_scores(result, suite)
    print(scoring.format_report(scores, args.user_id, args.user_name))

    if write_json:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        identity = args.user_id or "anonymous"
        path = args.output or os.path.join(_ROOT_DIR, "reports",
                                           f"score_{identity}_{timestamp}.json")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        payload = {
            "user_id": args.user_id,
            "user_name": args.user_name,
            "timestamp": timestamp,
            "scores": scores,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"Result archived to: {path}")

    return 0 if result.wasSuccessful() else 1


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "test":
        return _run(args, write_json=False)
    if args.command == "score":
        return _run(args, write_json=True)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
