"""Command-line entry point for the data processing and testing platform.

Examples:
    python src/main.py --user-id E1001 --name "Alice" --command all
    python src/main.py --command demo
    python src/main.py --command test --user-id E1001
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
ROOT = SRC_DIR.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import score  # noqa: E402
import utils  # noqa: E402


def run_demo() -> None:
    """Execute every data processing function once and print the results."""
    print("-- Data Processing Demo --")
    print("compare_numbers(1, 2) =", utils.compare_numbers(1, 2))
    print("compare_numbers(2, 2) =", utils.compare_numbers(2, 2))
    print("compare_numbers(3, 2) =", utils.compare_numbers(3, 2))

    values = [1, 5, 10, 15, 20]
    print("filter_data(values, x > 8) =",
          utils.filter_data(values, lambda x: x > 8))

    add_ten = utils.create_adder(10)
    print("create_adder(10)(5) =", add_ten(5))

    print("extract_unique(['a','b','a','c']) =",
          utils.extract_unique(["a", "b", "a", "c"]))

    template = {"host": "$HOST", "ports": ["$HOST", 8080], "name": "$HOST"}
    print("recursive_replace(template, '$HOST', 'localhost') =",
          utils.recursive_replace(template, "$HOST", "localhost"))

    labels = {"status": ["A", "B"], "code": "A"}
    print("batch_map_replace(labels, {'A': 'Active', 'B': 'Blocked'}) =",
          utils.batch_map_replace(labels, {"A": "Active", "B": "Blocked"}))
    print()


def archive_report(report: dict, report_dir: Path, user_id: str, name: str) -> Path:
    """Save the scoring report with identity information for archiving."""
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    report_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in user_id)
    path = report_dir / f"{safe_id}_{timestamp}.json"
    payload = {
        "user_id": user_id,
        "name": name,
        "timestamp": timestamp,
        "report": report,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Local data processing and automated testing platform.",
    )
    parser.add_argument("--user-id", "--employee-id", dest="user_id",
                        default="anonymous",
                        help="Employee ID or user identifier used for archiving.")
    parser.add_argument("--name", default="",
                        help="Name of the submitter.")
    parser.add_argument("--command", choices=["all", "demo", "test"], default="all",
                        help="all: demo + tests + score; demo: run demo only; "
                             "test: run tests and score only.")
    parser.add_argument("--report-dir", default=str(ROOT / "reports"),
                        help="Directory where score reports are archived.")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    print(f"User ID: {args.user_id}  Name: {args.name or '-'}")
    print()

    exit_code = 0

    if args.command in ("all", "demo"):
        run_demo()

    if args.command in ("all", "test"):
        report = score.run_scoring(score.TESTS_DIR)
        print(score.format_report(report))
        archived = archive_report(report, Path(args.report_dir), args.user_id, args.name)
        print(f"Report archived to {archived}")
        if not (report["total"] and report["passed"] == report["total"]):
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
