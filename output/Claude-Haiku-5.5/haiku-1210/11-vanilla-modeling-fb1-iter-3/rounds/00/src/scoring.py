"""Local scoring script.

Runs the unit tests of every functional module, computes per-module pass
rates and scores, and produces a total score. Results can be archived as a
JSON report that carries the submitter's identity.
"""

import datetime
import io
import json
import os
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass, field
from typing import List, Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "reports")


@dataclass(frozen=True)
class ModuleSpec:
    """Describes a functional module and the test file that verifies it."""

    name: str
    description: str
    test_file: str


MODULES: List[ModuleSpec] = [
    ModuleSpec(
        name="utils",
        description="Data processing module (src/utils.py)",
        test_file="test_utils.py",
    ),
]


@dataclass
class ModuleScore:
    """Test outcome and score of a single module."""

    module_name: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    pass_rate: float = 0.0
    score: float = 0.0
    note: str = ""
    failed_tests: List[str] = field(default_factory=list)


@dataclass
class TestRun:
    """Result of one scoring run, including submitter identity."""

    run_id: str
    timestamp: str
    employee_id: str
    name: str
    submission_id: str
    total_score: float
    pass_rate: float
    modules: List[ModuleScore] = field(default_factory=list)


def ensure_import_path() -> None:
    """Make src/ importable so that test files can ``import utils``."""
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)


def run_module_tests(spec: ModuleSpec) -> ModuleScore:
    """Run the test file of one module and compute its pass rate and score."""
    ensure_import_path()
    score = ModuleScore(module_name=spec.name)
    test_path = os.path.join(TESTS_DIR, spec.test_file)
    if not os.path.isfile(test_path):
        score.note = f"test file not found: {spec.test_file}"
        return score

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=TESTS_DIR,
        pattern=spec.test_file,
        top_level_dir=TESTS_DIR,
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)

    failures = list(result.failures) + list(result.errors)
    score.total = result.testsRun
    score.failed = len(failures)
    score.skipped = len(result.skipped)
    score.passed = max(score.total - score.failed - score.skipped, 0)
    score.failed_tests = [test.id() for test, _ in failures]
    if score.total:
        score.pass_rate = round(score.passed / score.total, 4)
    score.score = round(score.pass_rate * 100.0, 2)
    if score.total == 0:
        score.note = "no tests were collected"
    return score


def run_scoring(employee_id: str = "UNKNOWN", name: str = "UNKNOWN") -> TestRun:
    """Run all module tests and build a TestRun summary."""
    module_scores = [run_module_tests(spec) for spec in MODULES]
    total_score = 0.0
    pass_rate = 0.0
    if module_scores:
        total_score = round(sum(m.score for m in module_scores) / len(module_scores), 2)
        pass_rate = round(sum(m.pass_rate for m in module_scores) / len(module_scores), 4)
    return TestRun(
        run_id=uuid.uuid4().hex,
        timestamp=datetime.datetime.now().isoformat(timespec="seconds"),
        employee_id=employee_id,
        name=name,
        submission_id=uuid.uuid4().hex[:12],
        total_score=total_score,
        pass_rate=pass_rate,
        modules=module_scores,
    )


def format_report(run: TestRun) -> str:
    """Render a human-readable score report."""
    lines = [
        "=" * 60,
        "Local Score Report",
        "=" * 60,
        f"Run ID        : {run.run_id}",
        f"Submission ID : {run.submission_id}",
        f"Timestamp     : {run.timestamp}",
        f"Employee ID   : {run.employee_id}",
        f"Name          : {run.name}",
        "-" * 60,
        f"{'Module':<12}{'Total':>8}{'Passed':>9}{'Failed':>9}{'Pass %':>10}{'Score':>9}",
    ]
    for m in run.modules:
        lines.append(
            f"{m.module_name:<12}{m.total:>8}{m.passed:>9}{m.failed:>9}"
            f"{m.pass_rate * 100:>9.2f}%{m.score:>9.2f}"
        )
        if m.note:
            lines.append(f"  note: {m.note}")
        for test_id in m.failed_tests:
            lines.append(f"  FAILED: {test_id}")
    lines.append("-" * 60)
    lines.append(f"Overall pass rate: {run.pass_rate * 100:.2f}%")
    lines.append(f"TOTAL SCORE      : {run.total_score:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(run: TestRun, output_dir: Optional[str] = None) -> str:
    """Archive the run as JSON and return the file path."""
    output_dir = output_dir or DEFAULT_OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    file_name = f"score_{run.employee_id}_{run.submission_id}.json".replace(os.sep, "_")
    path = os.path.join(output_dir, file_name)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(asdict(run), handle, indent=2, ensure_ascii=False)
    return path
