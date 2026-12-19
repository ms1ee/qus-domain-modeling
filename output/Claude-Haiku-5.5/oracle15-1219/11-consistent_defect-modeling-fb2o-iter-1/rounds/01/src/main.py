"""Command-line entry point.

Usage:
    python src/main.py --employee-id E1001 --name "Alice"
    python -m src.main --employee-id E1001 --name "Alice" --strict
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SRC_DIR)
for _path in (_PROJECT_ROOT, _SRC_DIR):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import utils  # noqa: E402
from models import ExecutionRun, ScoreReport, UserIdentity  # noqa: E402
from scoring import calculate_scores  # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Data processing and automated testing platform."
    )
    parser.add_argument("--employee-id", required=True, help="Submitter employee ID")
    parser.add_argument("--name", required=True, help="Submitter name")
    parser.add_argument(
        "--output-dir",
        default=os.path.join(_PROJECT_ROOT, "reports"),
        help="Directory for score report JSON files (default: ./reports)",
    )
    parser.add_argument(
        "--tests-dir",
        default=os.path.join(_PROJECT_ROOT, "tests"),
        help="Directory containing unit tests (default: ./tests)",
    )
    parser.add_argument("--skip-demo", action="store_true", help="Skip the function demonstration")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with status 1 if any unit test fails",
    )
    return parser.parse_args(argv)


def run_demonstration():
    """Execute every platform function once with sample data and print results."""
    print("== Function demonstration ==")
    print(f"compare_numbers(3, 5)            -> {utils.compare_numbers(3, 5)}")
    print(f"compare_numbers(5, 5)            -> {utils.compare_numbers(5, 5)}")
    print(f"compare_numbers(7, 2)            -> {utils.compare_numbers(7, 2)}")
    print(f"filter_data([1..6], even)        -> {utils.filter_data(range(1, 7), lambda x: x % 2 == 0)}")
    add10 = utils.create_adder(10)
    print(f"create_adder(10)(5)              -> {add10(5)}")
    print(f"extract_unique(['a','b','a','c']) -> {utils.extract_unique(['a', 'b', 'a', 'c'])}")
    nested = {"x": [1, {"y": 1}], "z": 2}
    print(f"recursive_replace(nested, 1, 9)  -> {utils.recursive_replace(nested, 1, 9)}")
    print(
        "batch_map_replace(['a','b'], map) -> "
        f"{utils.batch_map_replace(['a', 'b'], {'a': 'alpha', 'b': 'beta'})}"
    )
    print()


def _iso(value):
    return value.isoformat() if value is not None else None


def write_report(output_dir, identity, run, module_scores, total_score, results, generated_at):
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"score_report_{run.runId}.json")
    payload = {
        "identity": {"employeeId": identity.employeeId, "name": identity.name},
        "execution": {
            "runId": run.runId,
            "startedAt": _iso(run.startedAt),
            "finishedAt": _iso(run.finishedAt),
            "status": run.status,
        },
        "moduleScores": [
            {"moduleName": m.moduleName, "passRate": m.passRate, "score": m.score}
            for m in module_scores
        ],
        "unitTests": [
            {"testName": r.testName, "scenarioType": r.scenarioType, "passed": r.passed}
            for r in results
        ],
        "totalScore": total_score,
        "generatedAt": _iso(generated_at),
        "outputPath": output_path,
    }
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return output_path


def print_summary(identity, module_scores, total_score, results):
    print("== Score report ==")
    print(f"Submitter: {identity.name} ({identity.employeeId})")
    print(f"{'Module':<24}{'Pass rate':>12}{'Score':>10}")
    for m in module_scores:
        print(f"{m.moduleName:<24}{m.passRate * 100:>11.2f}%{m.score:>10.2f}")
    passed = sum(1 for r in results if r.passed)
    print(f"Unit tests: {passed}/{len(results)} passed")
    print(f"TOTAL SCORE: {total_score:.2f} / 100")


def main(argv=None):
    args = parse_args(argv)

    identity = UserIdentity(employeeId=args.employee_id, name=args.name)
    run = ExecutionRun(
        runId=uuid.uuid4().hex,
        startedAt=datetime.now(),
        finishedAt=None,
        status="RUNNING",
    )

    if not args.skip_demo:
        run_demonstration()

    module_scores, total_score, results = calculate_scores(args.tests_dir)

    generated_at = datetime.now()
    run.finishedAt = generated_at
    run.status = "COMPLETED"

    output_path = write_report(
        args.output_dir, identity, run, module_scores, total_score, results, generated_at
    )
    report = ScoreReport(
        totalScore=total_score,
        generatedAt=generated_at,
        outputPath=output_path,
        moduleScores=module_scores,
    )

    print_summary(identity, report.moduleScores, report.totalScore, results)
    print(f"Report written to: {report.outputPath}")

    if args.strict and any(not r.passed for r in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
