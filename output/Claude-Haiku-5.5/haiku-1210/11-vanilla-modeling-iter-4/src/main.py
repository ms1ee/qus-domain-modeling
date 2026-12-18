"""Command-line entry point for the localized data processing and testing platform.

Examples:
    python src/main.py
    python src/main.py --employee-id E1001 --name "Alice" --format json --output reports/alice.json
    python src/main.py --demo
"""

import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402
from models import PLATFORM, TestRun, User  # noqa: E402

EXIT_OK = 0
EXIT_TESTS_FAILED = 1
EXIT_USAGE_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description=f"{PLATFORM.name} v{PLATFORM.version}: run unit tests and generate a local score report.",
    )
    parser.add_argument("--employee-id", dest="employee_id", help="Employee ID of the submitter.")
    parser.add_argument("--name", help="Name of the submitter.")
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=["text", "json"],
        default="text",
        help="Report output format (default: text).",
    )
    parser.add_argument("--output", help="Optional file path to archive the report.")
    parser.add_argument(
        "--tests-dir",
        dest="tests_dir",
        default=str(PROJECT_ROOT / "tests"),
        help="Directory containing unit tests (default: <project>/tests).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Also print a demonstration of every data processing operation.",
    )
    parser.add_argument("--version", action="version", version=PLATFORM.version)
    return parser


def run_demo() -> None:
    """Print a demonstration of each data processing operation."""
    print("--- Demo: Data Processing Operations ---")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 5)            ->", utils.compare_numbers(7, 5))
    print("filter_data([1,2,3,4], even)     ->", utils.filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    add_ten = utils.create_adder(10)
    print("create_adder(10)(5)              ->", add_ten(5))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    config = {"env": "{ENV}", "items": ["{ENV}", "prod"], "nested": {"host": "{ENV}"}}
    print("recursive_replace(config)        ->", utils.recursive_replace(config, "{ENV}", "staging"))
    print(
        "batch_map_replace(['a','b'])     ->",
        utils.batch_map_replace(["a", "b", "c"], {"a": "alpha", "b": "beta"}),
    )
    print("--- End of demo ---")


def main(argv=None) -> int:
    args_list = list(argv) if argv is not None else sys.argv[1:]
    parser = build_parser()
    args = parser.parse_args(args_list)

    user = None
    if args.employee_id or args.name:
        user = User(employee_id=args.employee_id or "UNKNOWN", name=args.name or "UNKNOWN")

    if args.demo:
        run_demo()

    tests_dir = Path(args.tests_dir).resolve()
    if not tests_dir.is_dir():
        print(f"error: tests directory not found: {tests_dir}", file=sys.stderr)
        return EXIT_USAGE_ERROR

    run = TestRun(
        run_id=uuid.uuid4().hex,
        timestamp=datetime.now(),
        command="main.py " + " ".join(args_list),
        status="RUNNING",
    )

    outcomes, successful = scoring.run_tests(tests_dir, SRC_DIR)
    all_passed = successful and all(outcome.passed for outcome in outcomes)
    run.status = "PASSED" if all_passed else "FAILED"

    report = scoring.build_report(user, outcomes, run, args.output_format)
    content = scoring.format_report(report, args.output_format)
    print(content)

    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = Path.cwd() / output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if args.output_format == "json":
            archive = {"report": report.to_dict(), "tests": [
                {"test_id": o.test_id, "passed": o.passed, "message": o.message} for o in outcomes
            ]}
            output_path.write_text(json.dumps(archive, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            output_path.write_text(content + "\n", encoding="utf-8")
        print(f"Report archived to: {output_path}")

    return EXIT_OK if all_passed else EXIT_TESTS_FAILED


if __name__ == "__main__":
    sys.exit(main())
