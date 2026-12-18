"""Command-line entry point for the data processing and testing platform.

Examples:
    python -m src.cli                                  # demo + tests + score
    python -m src.cli --employee-id E1001 --name Alice test
    python -m src.cli --employee-id E1001 --name Alice score
"""

import argparse
import sys
import unittest
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import scoring  # noqa: E402
import utils  # noqa: E402
from scoring import UserIdentity, MODULES  # noqa: E402

PLATFORM_NAME = "DataProcessingTestPlatform"
PLATFORM_VERSION = "1.0.0"
COMMANDS = ("all", "demo", "test", "score")


@dataclass
class Execution:
    command: str
    startedAt: datetime
    status: str = "running"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dataplatform",
        description="Localized data processing and automated testing platform.",
    )
    parser.add_argument("--employee-id", default="anonymous", help="Employee ID of the submitter")
    parser.add_argument("--name", default="anonymous", help="Name of the submitter")
    parser.add_argument(
        "command",
        nargs="?",
        choices=COMMANDS,
        default="all",
        help="all (default): demo + test + score; demo: run examples; "
             "test: run unit tests; score: run tests and write score report",
    )
    return parser


def run_demo() -> None:
    print("== Data processing demo ==")
    print("compare_numbers(3, 5)            ->", utils.compare_numbers(3, 5))
    print("compare_numbers(5, 5)            ->", utils.compare_numbers(5, 5))
    print("compare_numbers(7, 2)            ->", utils.compare_numbers(7, 2))
    print("filter_data([1..10], even)       ->",
          utils.filter_data(range(1, 11), lambda x: x % 2 == 0))
    add5 = utils.create_adder(5)
    print("create_adder(5)(10)              ->", add5(10))
    print("extract_unique([3,1,3,2,1])      ->", utils.extract_unique([3, 1, 3, 2, 1]))
    print("recursive_replace(nested, 'a', 'z'):")
    nested = {"k1": ["a", {"inner": "a"}], "k2": ("a", "b")}
    print("  ->", utils.recursive_replace(nested, "a", "z"))
    print("batch_map_replace(['x','y'], {'x': 1, 'y': 2}) ->",
          utils.batch_map_replace(["x", "y"], {"x": 1, "y": 2}))


def run_tests() -> bool:
    print("== Unit tests ==")
    all_ok = True
    combined = unittest.TestSuite()
    for spec in MODULES:
        suite, error = scoring.load_module_suite(spec)
        if suite is None:
            print(f"[{spec.name}] {error}")
            all_ok = False
            continue
        combined.addTests(suite)
    result = unittest.TextTestRunner(verbosity=2).run(combined)
    return all_ok and result.wasSuccessful()


def run_score(identity: UserIdentity) -> Optional[scoring.ScoringReport]:
    print("== Scoring ==")
    report = scoring.generate_report(identity)
    print(f"{'Module':<12}{'Tests':>8}{'Passed':>9}{'PassRate':>11}{'Score':>9}  Note")
    for s in report.moduleScores:
        print(f"{s.name:<12}{s.testsRun:>8}{s.testsPassed:>9}{s.passRate:>11.2%}{s.score:>9.2f}  {s.error}")
    print(f"Total score: {report.totalScore:.2f} / 100")
    print(f"Report written to: {report.outputPath}")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    identity = UserIdentity(employeeId=args.employee_id, name=args.name)
    execution = Execution(command=" ".join(sys.argv), startedAt=datetime.now())

    print(f"{PLATFORM_NAME} v{PLATFORM_VERSION}")
    print(f"Submitter: {identity.name} ({identity.employeeId})")
    print(f"Started at: {execution.startedAt.isoformat(timespec='seconds')}")

    command = args.command
    ok = True
    try:
        if command in ("all", "demo"):
            run_demo()
        if command in ("all", "test", "score"):
            ok = run_tests()
        if command in ("all", "score"):
            run_score(identity)
        execution.status = "success" if ok else "failed"
    except Exception as exc:  # noqa: BLE001 - surface unexpected failures
        execution.status = "error"
        print(f"Execution error: {exc}", file=sys.stderr)
        return 2

    print(f"Execution status: {execution.status}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
