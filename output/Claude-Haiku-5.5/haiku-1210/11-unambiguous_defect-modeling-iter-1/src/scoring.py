"""Local scoring script.

Runs the unit tests in the ``tests/`` directory, computes per-module pass
rates and scores, and produces a score report that can be printed or saved
as JSON.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import sys
import unittest
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from . import config

SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent
TESTS_DIR = ROOT_DIR / "tests"


@dataclass
class ModuleScore:
    """Score of one functional module, derived from its unit tests."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    failed_tests: List[str] = field(default_factory=list)


@dataclass
class ScoreReport:
    """Aggregated score report for a run of the scoring script."""

    total_score: float
    generated_at: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    identity: Optional[Dict[str, str]] = None
    command_line: str = ""
    scoring_script: str = config.SCORING_SCRIPT_NAME
    scoring_version: str = config.SCORING_SCRIPT_VERSION

    @property
    def all_passed(self) -> bool:
        """True when at least one test ran and none failed."""
        if not self.module_scores:
            return False
        return all(not m.failed_tests for m in self.module_scores)

    def to_dict(self) -> dict:
        return asdict(self)


def _ensure_import_paths() -> None:
    """Make both the project root and ``src/`` importable for the tests."""
    for path in (str(ROOT_DIR), str(SRC_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)


def _iter_tests(suite) -> Iterator[unittest.TestCase]:
    """Flatten a (possibly nested) unittest suite into individual tests."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


def _module_name(test) -> str:
    """Derive the functional module name from a test, e.g. test_utils -> utils."""
    module = type(test).__module__ or ""
    name = module.rsplit(".", 1)[-1]
    if name.startswith("test_"):
        name = name[len("test_"):]
    return name


def run_scoring(
    tests_dir: Path = TESTS_DIR,
    identity: Optional[Dict[str, str]] = None,
    command_line: str = "",
) -> ScoreReport:
    """Run all unit tests, compute module scores and return a ScoreReport."""
    _ensure_import_paths()
    tests_dir = Path(tests_dir)

    if tests_dir.is_dir():
        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=str(tests_dir),
            pattern="test_*.py",
            top_level_dir=str(tests_dir),
        )
    else:
        suite = unittest.TestSuite()

    all_tests = list(_iter_tests(suite))

    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    failed_ids = {test.id() for test, _ in result.failures}
    failed_ids |= {test.id() for test, _ in result.errors}
    failed_ids |= {test.id() for test in result.unexpectedSuccesses}

    groups: Dict[str, dict] = {}
    for test in all_tests:
        name = _module_name(test)
        group = groups.setdefault(name, {"total": 0, "failed": []})
        group["total"] += 1
        if test.id() in failed_ids:
            group["failed"].append(test.id())

    module_scores: List[ModuleScore] = []
    for name in sorted(groups):
        group = groups[name]
        total = group["total"]
        passed = total - len(group["failed"])
        pass_rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                module_name=name,
                total_tests=total,
                passed_tests=passed,
                pass_rate=round(pass_rate, 4),
                score=round(pass_rate * 100.0, 2),
                failed_tests=list(group["failed"]),
            )
        )

    if module_scores:
        total_score = round(sum(m.score for m in module_scores) / len(module_scores), 2)
    else:
        total_score = 0.0

    return ScoreReport(
        total_score=total_score,
        generated_at=dt.datetime.now().isoformat(timespec="seconds"),
        module_scores=module_scores,
        identity=dict(identity) if identity else None,
        command_line=command_line,
    )


def format_report(report: ScoreReport) -> str:
    """Return a human-readable text version of the score report."""
    lines = [
        "=" * 64,
        f"Score report ({report.scoring_script} v{report.scoring_version})",
        f"Generated at: {report.generated_at}",
    ]
    if report.identity:
        lines.append(
            f"Submitted by: {report.identity.get('name', '')} "
            f"(employee ID: {report.identity.get('employeeId', '')})"
        )
    if report.command_line:
        lines.append(f"Command line: {report.command_line}")
    lines.append("-" * 64)

    if not report.module_scores:
        lines.append("No tests were found.")
    for module in report.module_scores:
        lines.append(
            f"Module {module.module_name:<20} tests: {module.total_tests:>3}  "
            f"passed: {module.passed_tests:>3}  "
            f"pass rate: {module.pass_rate * 100:6.2f}%  "
            f"score: {module.score:6.2f}"
        )
        for failed in module.failed_tests:
            lines.append(f"    FAILED: {failed}")

    lines.append("-" * 64)
    lines.append(f"Total score: {report.total_score:.2f} / 100")
    lines.append("=" * 64)
    return "\n".join(lines)


def write_report_json(report: ScoreReport, path) -> Path:
    """Save the score report as JSON and return the written path."""
    path = Path(path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(report.to_dict(), handle, indent=2, ensure_ascii=False)
    return path
