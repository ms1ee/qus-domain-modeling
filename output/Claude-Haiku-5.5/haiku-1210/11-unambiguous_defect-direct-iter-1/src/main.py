"""Command-line entry point.

Usage:
    python src/main.py [demo|test|score|all] [--user-id ID] [--name NAME]

Commands:
    demo   Run example calls of every data processing function.
    test   Run all unit tests.
    score  Run tests per module and print pass rates and total score.
    all    Run demo, score, and archive results (default).

Results are archived as JSON in the project's results/ directory together with
the submitter's identity.
"""

import argparse
import datetime
import json
import os
import re
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import utils  # noqa: E402
import scorer  # noqa: E402

RESULTS_DIR = os.path.join(scorer.PROJECT_ROOT, "results")


def run_demo():
    """Print example usage of every utility function."""
    print("compare_numbers(3, 5) ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5) ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5) ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], lambda x: x % 2 == 0) ->",
          utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add10 = utils.create_adder(10)
    print("create_adder(10)(5) ->", add10(5))
    print("extract_unique([3,1,3,2,1]) ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace({'a': [1, {'b': 1}]}, 1, 9) ->",
          utils.recursive_replace({"a": [1, {"b": 1}]}, 1, 9))
    print("batch_map_replace(['cat', 'dog', 'bird'], {('cat', 'dog'): 'pet', 'bird': 'wing'}) ->",
          utils.batch_map_replace(["cat", "dog", "bird"],
                                  {("cat", "dog"): "pet", "bird": "wing"}))


def _safe_name(value):
    """Keep only filesystem-safe characters."""
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "_", value or "")
    return cleaned or "anonymous"


def archive_results(user_id, name, report):
    """Write the report with identity information to results/ and return the path."""
    os.makedirs(RESULTS_DIR, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = "{}_{}.json".format(_safe_name(user_id), timestamp)
    path = os.path.join(RESULTS_DIR, filename)
    payload = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(),
        "report": report,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    return path


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform.")
    parser.add_argument("command", nargs="?", default="all",
                        choices=["demo", "test", "score", "all"],
                        help="Action to perform (default: all).")
    parser.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or identifier of the submitter.")
    parser.add_argument("--name", dest="name", default=None,
                        help="Name of the submitter.")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    exit_code = 0

    if args.command in ("demo", "all"):
        run_demo()

    if args.command == "test":
        if not scorer.run_tests():
            exit_code = 1

    if args.command in ("score", "all"):
        if args.user_id or args.name:
            print("Submitter: user_id={} name={}".format(args.user_id, args.name))
        report = scorer.score_tests()
        scorer.print_report(report)
        if args.command == "all":
            path = archive_results(args.user_id, args.name, report)
            print("Results archived to {}".format(path))
        if not scorer.all_passed(report):
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
