"""Command-line entry point.

Examples:
    python src/cli.py --id E1001 --name "Alice"
    python src/cli.py --id E1001 --name "Alice" --output reports/alice.json
    python src/cli.py --demo
"""

import argparse
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from scoring import run_scores  # noqa: E402
from utils import (  # noqa: E402
    batch_map_replace,
    compare_numbers,
    create_adder,
    extract_unique,
    filter_data,
    recursive_replace,
)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run the data processing self-check and produce a score report."
    )
    parser.add_argument("--id", dest="employee_id", default="unknown",
                        help="Employee ID used to identify the submission.")
    parser.add_argument("--name", dest="name", default="unknown",
                        help="Participant name used to identify the submission.")
    parser.add_argument("--output", dest="output", default=None,
                        help="Optional path to archive the report as JSON.")
    parser.add_argument("--demo", action="store_true",
                        help="Print usage examples of every utility before scoring.")
    return parser


def run_demo():
    print("== Demo ==")
    print("compare_numbers(1, 2) =", compare_numbers(1, 2))
    print("filter_data([1, 2, 3, 4], even) =",
          filter_data([1, 2, 3, 4], lambda x: x % 2 == 0))
    print("create_adder(5)(10) =", create_adder(5)(10))
    print("extract_unique([1, 2, 1, 3]) =", extract_unique([1, 2, 1, 3]))
    print("recursive_replace({'a': [1, 2]}, 1, 0) =",
          recursive_replace({"a": [1, 2]}, 1, 0))
    print("batch_map_replace(['a', 'b'], {'a': 'x'}) =",
          batch_map_replace(["a", "b"], {"a": "x"}))
    print()


def format_report(report, employee_id, name, timestamp):
    lines = []
    lines.append("=" * 60)
    lines.append("Data Processing Self-Check Report")
    lines.append(f"Employee ID : {employee_id}")
    lines.append(f"Name        : {name}")
    lines.append(f"Timestamp   : {timestamp}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<22}{'Passed':>8}{'Total':>8}{'Pass %':>10}")
    lines.append("-" * 60)
    for module_name, info in report["modules"].items():
        lines.append(f"{module_name:<22}{info['passed']:>8}{info['total']:>8}"
                     f"{info['pass_rate']:>10.2f}")
    lines.append("-" * 60)
    for module_name, info in report["modules"].items():
        lines.append(f"[{module_name}]")
        for item in info["details"]:
            status = "PASS" if item["passed"] else "FAIL"
            lines.append(f"  {status}  {item['check']}")
    lines.append("-" * 60)
    lines.append(f"Total score: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        run_demo()

    timestamp = datetime.datetime.now().isoformat(timespec="seconds")
    report = run_scores()

    print(format_report(report, args.employee_id, args.name, timestamp))

    if args.output:
        archive = {
            "employee_id": args.employee_id,
            "name": args.name,
            "timestamp": timestamp,
            "total_score": report["total_score"],
            "modules": report["modules"],
        }
        directory = os.path.dirname(os.path.abspath(args.output))
        os.makedirs(directory, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(archive, fh, indent=2, ensure_ascii=False)
        print(f"Report archived to: {args.output}")

    return 0 if report["total_score"] == 100 else 1


if __name__ == "__main__":
    sys.exit(main())
