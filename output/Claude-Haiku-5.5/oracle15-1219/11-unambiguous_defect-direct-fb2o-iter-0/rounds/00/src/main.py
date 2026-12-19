"""Command-line entry point of the data processing and testing platform.

Examples:
    python src/main.py                       # run demo, tests and scoring
    python src/main.py demo
    python src/main.py test
    python src/main.py score --user-id E1001 --name "Alice"
"""

import argparse
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import score  # noqa: E402
import utils  # noqa: E402

COMMANDS = ("all", "demo", "test", "score")


def run_demo():
    """Print sample output of every data processing function."""
    print("== Numeric Comparator ==")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(5, 5) =", utils.compare_numbers(5, 5))
    print("compare_numbers(3.5, 2) =", utils.compare_numbers(3.5, 2))

    print("\n== Conditional Filter ==")
    values = [1, -2, 3, -4, 5]
    print("filter_data(values, x > 0) =",
          utils.filter_data(values, lambda x: x > 0))

    print("\n== Dynamic Adder Generator ==")
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("\n== Unique List Extractor ==")
    print("extract_unique([3, 1, 3, 2, 1]) =",
          utils.extract_unique([3, 1, 3, 2, 1]))

    print("\n== Recursive Replacer ==")
    config = {"host": "{env}", "ports": [80, "{env}"],
              "nested": {"name": "{env}"}}
    print("recursive_replace(config, '{env}', 'prod') =",
          utils.recursive_replace(config, "{env}", "prod"))

    print("\n== Batch Mapper & Replacer ==")
    mapping = {"red": "R", "green": "G", "blue": "B"}
    print("batch_map_replace(['red', 'blue', 'black'], mapping) =",
          utils.batch_map_replace(["red", "blue", "black"], mapping))
    return 0


def run_tests():
    """Run the unit tests verbosely and return an exit code."""
    suite = score.build_suite()
    result = score.run_tests(suite, verbosity=2)
    return 0 if result.wasSuccessful() else 1


def build_parser():
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("command", nargs="?", default="all", choices=COMMANDS,
                        help="all (default), demo, test or score.")
    parser.add_argument("--user-id", default=None,
                        help="Employee ID or other user identifier.")
    parser.add_argument("--name", default=None, help="User name.")
    parser.add_argument("--output-dir",
                        default=os.path.join(PROJECT_ROOT, "reports"),
                        help="Directory for JSON score reports "
                             "(empty string disables saving).")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.user_id or args.name:
        print(f"User ID: {args.user_id or '-'}  Name: {args.name or '-'}")

    exit_code = 0
    if args.command in ("all", "demo"):
        exit_code |= run_demo()

    if args.command in ("all", "test"):
        print()
        exit_code |= run_tests()

    if args.command in ("all", "score"):
        print()
        report = score.run_scoring(
            user_id=args.user_id,
            name=args.name,
            output_dir=args.output_dir or None,
        )
        if report["scores"]["total_score"] < 100.0:
            exit_code |= 1

    return 1 if exit_code else 0


if __name__ == "__main__":
    sys.exit(main())
