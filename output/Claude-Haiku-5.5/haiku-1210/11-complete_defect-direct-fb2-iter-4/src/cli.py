"""Command-line entry point.

Usage examples:
    python src/cli.py
    python src/cli.py --id E1001 --name Alice
    python src/cli.py --id E1001 --name Alice --report result.json
    python src/cli.py --skip-tests
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import utils  # noqa: E402
import score  # noqa: E402


def run_demo(out=print):
    out("Data Processing Module demo")
    out("-" * 40)
    out(f"compare_numbers(3, 5)            -> {utils.compare_numbers(3, 5)}")
    out(f"compare_numbers(5, 5)            -> {utils.compare_numbers(5, 5)}")
    out(f"compare_numbers(7, 5)            -> {utils.compare_numbers(7, 5)}")
    out(f"filter_data([1..6], even)        -> "
        f"{utils.filter_data([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0)}")
    add10 = utils.create_adder(10)
    out(f"create_adder(10)(5)             -> {add10(5)}")
    out(f"extract_unique([3,1,3,2,1])     -> {utils.extract_unique([3, 1, 3, 2, 1])}")
    out(f"recursive_replace(nested, 'x', 'y') -> "
        f"{utils.recursive_replace({'a': ['x', {'b': 'x'}]}, 'x', 'y')}")
    out(f"batch_map_replace(['cat','dog'], map) -> "
        f"{utils.batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'})}")
    out("")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing toolkit: demo and local test scoring."
    )
    parser.add_argument("--id", dest="user_id", default=None,
                        help="Employee ID used to mark the submission")
    parser.add_argument("--name", default=None, help="Submitter name")
    parser.add_argument("--report", default=None,
                        help="Write a JSON score report to this path")
    parser.add_argument("--skip-tests", action="store_true",
                        help="Only run the demo, skip tests and scoring")
    parser.add_argument("--no-demo", action="store_true",
                        help="Skip the functional demo")
    args = parser.parse_args(argv)

    if args.user_id or args.name:
        print(f"Submission by: {args.user_id or '-'} {args.name or ''}".rstrip())
        print()

    if not args.no_demo:
        run_demo()

    if args.skip_tests:
        return 0

    score_args = []
    if args.user_id:
        score_args += ["--id", args.user_id]
    if args.name:
        score_args += ["--name", args.name]
    if args.report:
        score_args += ["--report", args.report]
    return score.main(score_args)


if __name__ == "__main__":
    sys.exit(main())
