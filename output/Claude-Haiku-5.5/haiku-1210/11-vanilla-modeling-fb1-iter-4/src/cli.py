"""Command-line entry point for the data processing and testing platform.

Usage examples (from the project root):
    python src/cli.py demo
    python src/cli.py test  --employee-id E001 --name "Alice"
    python src/cli.py score --employee-id E001 --name "Alice" --output reports/score.json
    python src/cli.py all   --employee-id E001 --name "Alice" --format json

Exit code: 0 on success (all tests passed), 1 if any test failed or none ran,
2 for invalid arguments.
"""

import argparse
import json
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import scoring  # noqa: E402
import utils  # noqa: E402


def run_demo(stream=None):
    """Execute every processing function with small sample inputs and print results."""
    out = stream if stream is not None else sys.stdout
    print("== Data Processing Demo ==", file=out)
    print(f"compare_numbers(3, 5) = {utils.compare_numbers(3, 5)}", file=out)
    print(f"compare_numbers(5, 5) = {utils.compare_numbers(5, 5)}", file=out)
    print(f"compare_numbers(7, 5) = {utils.compare_numbers(7, 5)}", file=out)

    records = [{"id": 1, "ok": True}, {"id": 2, "ok": False}, {"id": 3, "ok": True}]
    print(f"filter_data(...ok only) = {utils.filter_data(records, lambda r: r['ok'])}", file=out)

    add_ten = utils.create_adder(10)
    print(f"create_adder(10)(5) = {add_ten(5)}", file=out)

    print(f"extract_unique([3,1,3,2,1]) = {utils.extract_unique([3, 1, 3, 2, 1])}", file=out)

    config = {"env": "dev", "hosts": ["dev", "localhost"], "nested": {"name": "dev"}}
    print(
        "recursive_replace(config, 'dev', 'prod') = "
        f"{utils.recursive_replace(config, 'dev', 'prod')}",
        file=out,
    )

    labels = ["red", "green", "blue"]
    print(
        "batch_map_replace(labels, {'red': 'R', 'blue': 'B'}) = "
        f"{utils.batch_map_replace(labels, {'red': 'R', 'blue': 'B'})}",
        file=out,
    )
    return 0


def build_parser():
    identity = argparse.ArgumentParser(add_help=False)
    identity.add_argument("--employee-id", dest="employee_id", default=None,
                          help="employee ID used to label the submission")
    identity.add_argument("--name", dest="name", default=None,
                          help="user name used to label the submission")
    identity.add_argument("--output", dest="output_path", default=None,
                          help="write the JSON score report to this file")
    identity.add_argument("--format", dest="output_format", choices=["text", "json"],
                          default="text", help="console output format")

    parser = argparse.ArgumentParser(
        prog="dataproc",
        description="Localized data processing and automated testing platform.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", parents=[identity], help="run the processing functions demo")
    sub.add_parser("test", parents=[identity], help="run unit tests and list each result")
    sub.add_parser("score", parents=[identity], help="run tests and print module scores")
    sub.add_parser("all", parents=[identity], help="run demo, tests and score report")
    return parser


def _format_identity(report):
    user = report["user"]
    sub_info = report["submission"]
    return [
        f"Employee ID : {user['employeeId']}",
        f"Name        : {user['name']}",
        f"Submission  : {sub_info['submissionId']}",
        f"Submitted at: {sub_info['submittedAt']}",
    ]


def format_tests(report):
    lines = ["== Test Results =="]
    for item in report["tests"]:
        status = "PASS" if item["passed"] else "FAIL"
        lines.append(f"[{status}] {item['name']} ({item['durationMs']:.2f} ms)")
        if item["errorMessage"] and not item["passed"]:
            lines.append(f"       {item['errorMessage']}")
    summary = report["summary"]
    lines.append(
        f"Ran {summary['testsRun']} tests: {summary['passed']} passed, {summary['failed']} failed"
    )
    return "\n".join(lines)


def format_scores(report):
    lines = ["== Score Report =="]
    lines.extend(_format_identity(report))
    lines.append("")
    lines.append(f"{'Module':<32}{'Passed':>10}{'Pass rate':>12}{'Score':>10}")
    for module in report["modules"]:
        rate = module["passRate"] * 100.0
        lines.append(
            f"{module['module']:<32}{str(module['passed']) + '/' + str(module['total']):>10}"
            f"{rate:>11.2f}%{module['score']:>10.2f}"
        )
    if not report["modules"]:
        lines.append("(no tests found)")
    lines.append("")
    lines.append(f"Total score: {report['totalScore']:.2f} / 100")
    return "\n".join(lines)


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code not in (0, None) else 0

    raw_args = argv if argv is not None else sys.argv[1:]
    command_line = " ".join(raw_args)

    if args.command in ("demo", "all"):
        if args.output_format == "text":
            run_demo()

    if args.command == "demo":
        return 0

    try:
        report = scoring.run_scoring(
            employee_id=args.employee_id,
            name=args.name,
            command_line=command_line,
            output_format=args.output_format,
            output_path=args.output_path,
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.output_format == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        if args.command in ("test", "all"):
            print(format_tests(report))
            print()
        if args.command in ("score", "all"):
            print(format_scores(report))
        if args.output_path:
            print(f"\nJSON report written to: {args.output_path}")

    summary = report["summary"]
    if summary["testsRun"] == 0 or summary["failed"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
