"""Local scoring and reporting.

Each functional module is scored by running its unit test file
(``tests/test_<module>.py``). The pass rate of each module is multiplied
by the module's share of the 100-point total score.
"""

import json
import os
import sys
import unittest
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.submission import Submission  # noqa: E402

TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")
DEFAULT_REPORT_DIR = os.path.join(PROJECT_ROOT, "reports")
FULL_SCORE = 100.0


@dataclass(frozen=True)
class ModuleSpec:
    """Description of a functional module and its unit test file."""

    name: str
    category: str
    description: str
    functions: Tuple[str, ...]
    test_file: str


MODULES: Tuple[ModuleSpec, ...] = (
    ModuleSpec(
        name="numeric_comparator",
        category="Data Processing",
        description="Universal numeric comparison",
        functions=("compare_numbers",),
        test_file="test_numeric_comparator.py",
    ),
    ModuleSpec(
        name="conditional_filter",
        category="Data Processing",
        description="Custom condition based list filtering",
        functions=("filter_data",),
        test_file="test_conditional_filter.py",
    ),
    ModuleSpec(
        name="dynamic_adder",
        category="Data Processing",
        description="Dynamically generated addition functions",
        functions=("create_adder",),
        test_file="test_dynamic_adder.py",
    ),
    ModuleSpec(
        name="unique_extractor",
        category="Data Processing",
        description="Order-preserving unique element extraction",
        functions=("extract_unique",),
        test_file="test_unique_extractor.py",
    ),
    ModuleSpec(
        name="recursive_replacer",
        category="Data Processing",
        description="Recursive replacement in nested structures",
        functions=("recursive_replace",),
        test_file="test_recursive_replacer.py",
    ),
    ModuleSpec(
        name="batch_mapper",
        category="Data Processing",
        description="Batch mapping and replacement",
        functions=("batch_map_replace",),
        test_file="test_batch_mapper.py",
    ),
)


@dataclass
class TestRun:
    """A single execution of the platform."""

    run_id: str
    start_time: datetime
    command: str

    @classmethod
    def create(cls, command: str) -> "TestRun":
        return cls(run_id=uuid.uuid4().hex, start_time=datetime.now(), command=command)


@dataclass
class ModuleScore:
    """Score of one functional module."""

    module: str
    total_tests: int
    passed: int
    failed: int
    skipped: int
    pass_rate: float
    score: float


@dataclass
class ScoringReport:
    """Aggregated scoring report of a test run."""

    run_id: str
    submission_id: Optional[str]
    employee_id: Optional[str]
    name: Optional[str]
    module_scores: List[ModuleScore]
    total_score: float
    generated_at: datetime

    def to_dict(self) -> dict:
        return asdict(self)


def count_module_tests(spec: ModuleSpec, tests_dir: str = TESTS_DIR) -> Tuple[int, int, int, int]:
    """Run the unit tests of one module silently.

    Returns:
        (total, passed, failed, skipped). A missing test file yields all zeros.
    """
    path = os.path.join(tests_dir, spec.test_file)
    if not os.path.isfile(path):
        return 0, 0, 0, 0
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=spec.test_file,
                            top_level_dir=tests_dir)
    result = unittest.TestResult()
    suite.run(result)
    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    return total, passed, failed, skipped


def score_modules(modules: Sequence[ModuleSpec] = MODULES,
                  tests_dir: str = TESTS_DIR) -> List[ModuleScore]:
    """Compute the score of every module.

    Each module has an equal share of FULL_SCORE; its score is
    share * pass_rate.
    """
    if not modules:
        return []
    share = FULL_SCORE / len(modules)
    scores: List[ModuleScore] = []
    for spec in modules:
        total, passed, failed, skipped = count_module_tests(spec, tests_dir)
        pass_rate = passed / total if total else 0.0
        scores.append(ModuleScore(
            module=spec.name,
            total_tests=total,
            passed=passed,
            failed=failed,
            skipped=skipped,
            pass_rate=round(pass_rate, 4),
            score=round(share * pass_rate, 2),
        ))
    return scores


def build_report(run: TestRun, module_scores: List[ModuleScore],
                 submission: Optional[Submission] = None) -> ScoringReport:
    """Build the scoring report for a run."""
    total = round(sum(s.score for s in module_scores), 2)
    user = submission.user if submission else None
    return ScoringReport(
        run_id=run.run_id,
        submission_id=submission.submission_id if submission else None,
        employee_id=user.employee_id if user else None,
        name=user.name if user else None,
        module_scores=list(module_scores),
        total_score=total,
        generated_at=datetime.now(),
    )


def _json_default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def save_report(report: ScoringReport, report_dir: str = DEFAULT_REPORT_DIR) -> str:
    """Write the report as JSON into ``report_dir`` and return the file path."""
    os.makedirs(report_dir, exist_ok=True)
    stamp = report.generated_at.strftime("%Y%m%d_%H%M%S")
    owner = report.employee_id or "anonymous"
    safe_owner = "".join(c if c.isalnum() or c in "-_" else "_" for c in owner)
    filename = f"score_{safe_owner}_{stamp}_{report.run_id[:8]}.json"
    path = os.path.join(report_dir, filename)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2, default=_json_default, ensure_ascii=False)
    return path


def run_all_tests(tests_dir: str = TESTS_DIR, verbosity: int = 1) -> unittest.TestResult:
    """Run every unit test under ``tests_dir`` and return the result."""
    if os.path.isdir(tests_dir):
        suite = unittest.TestLoader().discover(start_dir=tests_dir, top_level_dir=tests_dir)
    else:
        suite = unittest.TestSuite()
    runner = unittest.TextTestRunner(verbosity=verbosity)
    return runner.run(suite)
