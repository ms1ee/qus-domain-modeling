"""Command-line entry point for the data processing and testing platform.

Usage examples:
    python src/main.py                      # run demo, tests and scoring
    python src/main.py run                  # run demonstration only
    python src/main.py test                 # run unit tests only
    python src/main.py score --employee-id E001 --name "Alice" --format json
    python src/main.py score --output report.txt
"""

import argparse
import sys
from pathlib import Path

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo():
    """Demonstrate every processing function with sample data."""
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7.5, 2)          ->", utils.compare_numbers(7.5, 2))

    values = [1, 5, 10, 15, 20]
    print("filter_data(values, x > 8)       ->", utils.filter_data(values, lambda x: x > 8))

    add_five = utils.create_adder(5)
    print("create_adder(5)(10)              ->", add_five(10))

    dupes = ["u1", "u2", "u1", "u3", "u2"]
    print("extract_unique(dupes)            ->", utils.extract_unique(dupes))

    template = {"host": "$HOST", "ports": [80, "$PORT"], "nested": {"name": "$HOST"}}
    print(
        "recursive_replace(template)      ->",
        utils.recursive_replace(template, "$HOST", "localhost"),
    )

    labels = ["red", "green", ["blue", "red"]]
    print(
        "batch_map_replace(labels)        ->",
        utils.batch_map_replace(labels, {"red": "RED", "blue": "BLUE"}),
    )
    return 0


def run_tests():
    """Run unit tests and print a summary. Returns 0 if all passed, else 1."""
    print("== Unit tests ==")
    result = scoring.run_unit_tests()
    total = len(result.outcomes)
    passed = sum(1 for v in result.outcomes.values() if v)
    print(f"Ran {total} tests: {passed} passed, {total - passed} failed")
    for test_id, ok in result.outcomes.items():
        if not ok:
            print(f"  FAILED: {test_id}")
    return 0 if total == passed else 1


def run_score(args):
    """Run tests, compute the score report, print it and optionally write it to a file."""
    command_line = " ".join(sys.argv)
    result = scoring.run_unit_tests()
    report = scoring.build_report(
        result,
        employee_id=args.employee_id,
        name=args.name,
        command_line=command_line,
    )
    if args.format == "json":
        output = scoring.format_json_report(report)
    else:
        output = scoring.format_text_report(report)

    print(output)
    if args.output:
        out_path = Path(args.output)
        if out_path.parent and not out_path.parent.exists():
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output + "\n", encoding="utf-8")
        print(f"Report written to: {out_path}")
    return 0


def add_report_arguments(parser):
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Participant employee ID for identity marking")
    parser.add_argument("--name", dest="name", default=None,
                        help="Participant name for identity marking")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Score report output format (default: text)")
    parser.add_argument("--output", dest="output", default=None,
                        help="Optional file path to write the score report")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("run", help="Run the data processing demonstration")
    subparsers.add_parser("test", help="Run all unit tests")

    score_parser = subparsers.add_parser("score", help="Run tests and produce a score report")
    add_report_arguments(score_parser)

    all_parser = subparsers.add_parser("all", help="Run demo, tests and scoring (default)")
    add_report_arguments(all_parser)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    command = args.command or "all"

    if command == "run":
        return run_demo()
    if command == "test":
        return run_tests()
    if command == "score":
        return run_score(args)

    # command == "all"
    if not hasattr(args, "format"):
        args.format = "text"
        args.output = None
        args.employee_id = None
        args.name = None
    run_demo()
    print()
    test_status = run_tests()
    print()
    score_status = run_score(args)
    return test_status if test_status != 0 else score_status


if __name__ == "__main__":
    sys.exit(main())
