"""Local scoring script.

Discovers unit tests in the project's ``tests/`` directory, runs them,
computes per-module pass rates and scores, and produces a score report.
"""

from __future__ import annotations

import datetime as _dt
import sys
import time
import traceback
import unittest
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

SCRIPT_NAME = "ScoringScript"
SCRIPT_VERSION = "1.0.0"
MAX_MESSAGE_LENGTH = 2000

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"


@dataclass
class TestResult:
    name: str
    module: str
    status: str  # passed | failed | error | skipped
    durationMs: int
    message: str


@dataclass
class ModuleScore:
    module: str
    total: int
    passed: int
    failed: int
    errors: int
    skipped: int
    passRate: float
    score: float


def _module_label(test: unittest.TestCase) -> str:
    module = type(test).__module__
    if module.startswith("unittest"):
        return "load_errors"
    if module.startswith("test_"):
        return module[len("test_"):]
    return module


def _format_exc(err) -> str:
    text = "".join(traceback.format_exception(*err)).strip()
    if len(text) > MAX_MESSAGE_LENGTH:
        text = text[:MAX_MESSAGE_LENGTH] + "..."
    return text


class _RecordingResult(unittest.TestResult):
    """TestResult that records a TestResult entry for every executed test."""

    def __init__(self) -> None:
        super().__init__()
        self.records: List[TestResult] = []
        self._started = 0.0

    def startTest(self, test) -> None:  # noqa: N802 (unittest API)
        super().startTest(test)
        self._started = time.perf_counter()

    def _record(self, test, status: str, message: str = "") -> None:
        duration = int(round((time.perf_counter() - self._started) * 1000))
        self.records.append(
            TestResult(
                name=test.id(),
                module=_module_label(test),
                status=status,
                durationMs=duration,
                message=message,
            )
        )

    def addSuccess(self, test) -> None:  # noqa: N802
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err) -> None:  # noqa: N802
        super().addFailure(test, err)
        self._record(test, "failed", _format_exc(err))

    def addError(self, test, err) -> None:  # noqa: N802
        super().addError(test, err)
        self._record(test, "error", _format_exc(err))

    def addSkip(self, test, reason) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self._record(test, "skipped", str(reason))

    def addExpectedFailure(self, test, err) -> None:  # noqa: N802
        super().addExpectedFailure(test, err)
        self._record(test, "passed", "expected failure")

    def addUnexpectedSuccess(self, test) -> None:  # noqa: N802
        super().addUnexpectedSuccess(test)
        self._record(test, "failed", "unexpected success")


def run_tests(tests_dir: Path = TESTS_DIR, src_dir: Path = SRC_DIR) -> List[TestResult]:
    """Discover and run all tests under tests_dir, returning per-test results."""
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    tests_dir = Path(tests_dir)
    if not tests_dir.is_dir():
        return []
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern="test*.py",
        top_level_dir=str(tests_dir),
    )
    result = _RecordingResult()
    suite.run(result)
    return result.records


def compute_module_scores(records: List[TestResult]) -> List[ModuleScore]:
    """Aggregate per-test results into per-module pass rates and scores.

    passRate = passed / total (skipped tests count toward total, not passed).
    score    = passRate * 100, rounded to two decimals.
    """
    order: List[str] = []
    buckets: Dict[str, Dict[str, int]] = {}
    for rec in records:
        if rec.module not in buckets:
            order.append(rec.module)
            buckets[rec.module] = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0}
        bucket = buckets[rec.module]
        bucket["total"] += 1
        if rec.status == "passed":
            bucket["passed"] += 1
        elif rec.status == "failed":
            bucket["failed"] += 1
        elif rec.status == "error":
            bucket["errors"] += 1
        elif rec.status == "skipped":
            bucket["skipped"] += 1

    scores: List[ModuleScore] = []
    for module in order:
        b = buckets[module]
        pass_rate = round(b["passed"] / b["total"], 4) if b["total"] else 0.0
        scores.append(
            ModuleScore(
                module=module,
                total=b["total"],
                passed=b["passed"],
                failed=b["failed"],
                errors=b["errors"],
                skipped=b["skipped"],
                passRate=pass_rate,
                score=round(pass_rate * 100, 2),
            )
        )
    return scores


def build_report(records: List[TestResult]) -> dict:
    """Build the score report: per-module scores, total score and test details."""
    modules = compute_module_scores(records)
    total_score = round(sum(m.score for m in modules) / len(modules), 2) if modules else 0.0
    return {
        "script": SCRIPT_NAME,
        "scriptVersion": SCRIPT_VERSION,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "totalScore": total_score,
        "totalTests": len(records),
        "modules": [asdict(m) for m in modules],
        "tests": [asdict(r) for r in records],
    }


def format_report(report: dict) -> str:
    """Render a score report as human-readable text."""
    header = (
        f"{'Module':<22}{'Total':>7}{'Passed':>8}{'Failed':>8}"
        f"{'Errors':>8}{'Skipped':>9}{'PassRate':>10}{'Score':>9}"
    )
    lines = [
        "Score Report",
        f"Generated at: {report['generatedAt']}",
        "-" * len(header),
        header,
        "-" * len(header),
    ]
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<22}{m['total']:>7}{m['passed']:>8}{m['failed']:>8}"
            f"{m['errors']:>8}{m['skipped']:>9}{m['passRate'] * 100:>9.2f}%{m['score']:>9.2f}"
        )
    if not report["modules"]:
        lines.append("(no tests found)")
    lines.append("-" * len(header))
    lines.append(f"Total tests: {report['totalTests']}")
    lines.append(f"Total score: {report['totalScore']:.2f} / 100")
    return "\n".join(lines)


def score_platform(tests_dir: Path = TESTS_DIR, src_dir: Path = SRC_DIR) -> dict:
    """Run all tests and return the score report dictionary."""
    return build_report(run_tests(tests_dir, src_dir))


def main(argv: Optional[List[str]] = None) -> int:
    report = score_platform()
    print(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
