"""Command-line entry point.

Examples:
    python src/main.py run --user-id E1001 --name "Alice"
    python src/main.py test --user-id E1001
    python src/main.py score --user-id E1001 --name "Alice"
    python src/main.py demo
"""

import argparse
import datetime
import json
import os
import platform
import sys
import unittest

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)
import scoring  # noqa: E402


def run_demo():
    print("Numeric comparator:", compare_numbers(1, 2), compare_numbers(2, 2), compare_numbers(3, 2))
    print("Conditional filter:", filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add5 = create_adder(5)
    print("Dynamic adder (+5):", add5(10))
    print("Unique extractor:", extract_unique([3, 1, 3, 2, 1]))
    print("Recursive replace:", recursive_replace({"a": [1, "x", {"b": "x"}]}, "x", "y"))
    print("Batch map replace:", batch_map_replace(["cat", "dog", "fish"], {"cat": "kitten", "dog": "puppy"}))


def run_tests():
    tests_dir = os.path.join(ROOT_DIR, "tests")
    if not os.path.isdir(tests_dir):
        print("No tests directory found.")
        return False
    suite = unittest.defaultTestLoader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    return result.wasSuccessful()


def archive(user_id, name, payload):
    reports_dir = os.path.join(ROOT_DIR, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_id = (user_id or "anonymous").replace(os.sep, "_")
    path = os.path.join(reports_dir, f"{safe_id}_{stamp}.json")
    record = {
        "user_id": user_id,
        "name": name,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": platform.python_version(),
        **payload,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)
    return path


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--user-id", dest="user_id", default=None,
                        help="Employee ID or other identifier for result archiving")
    common.add_argument("--name", dest="name", default=None, help="Submitter name")

    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", parents=[common], help="Show demo of all utilities")
    sub.add_parser("test", parents=[common], help="Run all unit tests")
    sub.add_parser("score", parents=[common], help="Run tests and output local score")
    sub.add_parser("run", parents=[common], help="Demo, tests and score in one go")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    ok = True

    if args.command in ("demo", "run"):
        run_demo()

    if args.command in ("test", "run"):
        ok = run_tests() and ok

    if args.command in ("score", "run"):
        scores = scoring.compute_scores()
        print(scoring.format_report(scores))
        path = archive(args.user_id, args.name, {"scores": scores})
        print(f"Report archived to: {path}")
        ok = ok and scores["score"] == 100.0

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
