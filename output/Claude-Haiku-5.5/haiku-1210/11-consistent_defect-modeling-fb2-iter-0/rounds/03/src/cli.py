"""Command-line entry point for the data processing platform.

Usage examples (from the project root):
    python -m src.cli demo
    python -m src.cli test
    python -m src.cli score --employee-id E001 --name "Alice"
    python -m src.cli all --employee-id E001 --name "Alice" --output-dir results
"""

import argparse
import json
import os
import sys
from typing import List, Optional

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src import PLATFORM_NAME, __version__  # noqa: E402
from src import utils  # noqa: E402
from src.scoring import format_report, run_and_score  # noqa: E402
from src.submission import create_submission  # noqa: E402

DEFAULT_OUTPUT_DIR = os.path.join(_ROOT, "results")


def _add_common_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--employee-id", dest="employee_id", default=None,
                        help="Submitter employee ID (identity marking)")
    parser.add_argument("--name", dest="name", default=None,
                        help="Submitter name (identity marking)")
    parser.add_argument("--output-dir", dest="output_dir", default=None,
                        help=f"Directory for result archives (default: {DEFAULT_OUTPUT_DIR})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description=f"{PLATFORM_NAME} v{__version__}",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="Run every data processing function with sample data")
    p_demo.set_defaults(handler=cmd_demo)

    p_test = sub.add_parser("test", help="Run all unit tests in tests/")
    p_test.set_defaults(handler=cmd_test)

    p_score = sub.add_parser("score", help="Run tests and output module scores")
    _add_common_options(p_score)
    p_score.set_defaults(handler=cmd_score)

    p_all = sub.add_parser("all", help="Demo, run tests, score and archive the result")
    _add_common_options(p_all)
    p_all.set_defaults(handler=cmd_all)

    return parser


def cmd_demo(args) -> int:
    print("Numeric comparator:")
    print("  compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("  compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("  compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    print("Conditional filter:")
    print("  filter_data([1, -2, 3, -4], lambda x: x > 0) =",
          utils.filter_data([1, -2, 3, -4], lambda x: x > 0))

    print("Dynamic adder generator:")
    add5 = utils.create_adder(5)
    print("  create_adder(5)(10) =", add5(10))

    print("Unique list extractor:")
    print("  extract_unique(['a', 'b', 'a', 'c']) =",
          utils.extract_unique(["a", "b", "a", "c"]))

    print("Recursive replacer:")
    print("  recursive_replace({'k': [1, {'x': 1}]}, 1, 9) =",
          utils.recursive_replace({"k": [1, {"x": 1}]}, 1, 9))

    print("Batch mapper & replacer:")
    print("  batch_map_replace(['cat', 'dog'], {'cat': 'feline', 'dog': 'canine'}) =",
          utils.batch_map_replace(["cat", "dog"], {"cat": "feline", "dog": "canine"}))
    return 0


def cmd_test(args) -> int:
    outcomes, report = run_and_score()
    if not outcomes:
        print("No tests found in tests/.")
        return 1
    failed = [o for o in outcomes if not o.passed]
    print(f"Ran {len(outcomes)} test(s): {len(outcomes) - len(failed)} passed, {len(failed)} failed.")
    for o in failed:
        print(f"  FAILED: {o.testId}")
    return 0 if not failed else 1


def _archive(args, report, outcomes) -> Optional[str]:
    """Write a JSON archive containing submission identity and the score report."""
    output_dir = args.output_dir or DEFAULT_OUTPUT_DIR
    submission = create_submission(args.employee_id, args.name)
    record = {
        "platform": PLATFORM_NAME,
        "version": __version__,
        "submission": submission.to_dict(),
        "report": report.to_dict(),
        "tests": [o.__dict__ for o in outcomes],
    }
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{submission.identity_mark}_{submission.submission_id}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2, ensure_ascii=False)
    return path


def cmd_score(args) -> int:
    outcomes, report = run_and_score()
    print(format_report(report))
    path = _archive(args, report, outcomes)
    print(f"Result archived to: {path}")
    return 0


def cmd_all(args) -> int:
    print("[1/3] Demo")
    cmd_demo(args)
    print("\n[2/3] Tests")
    test_code = cmd_test(args)
    print("\n[3/3] Score")
    outcomes, report = run_and_score()
    print(format_report(report))
    path = _archive(args, report, outcomes)
    print(f"Result archived to: {path}")
    return test_code


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
