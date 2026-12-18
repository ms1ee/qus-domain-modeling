"""Local scoring script.

Runs each test module under tests/ (files named test_*.py), computes the
pass rate per module, and produces an overall score report.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
import io
import sys
import time
import unittest

SCRIPT_NAME = "local_scoring"
SCRIPT_VERSION = "1.0.0"

_SRC_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _SRC_DIR.parent
DEFAULT_TESTS_DIR = _ROOT_DIR / "tests"


@dataclass
class ModuleResult:
    """Test outcome statistics for a single module."""

    module: str
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration_ms: int = 0
    messages: list = field(default_factory=list)

    @property
    def pass_rate(self):
        """Pass rate in the range [0.0, 1.0]."""
        if self.total == 0:
            return 0.0
        return self.passed / self.total

    def to_dict(self):
        return {
            "module": self.module,
            "total": self.total,
            "passed": self.passed,
            "failed": self.failed,
            "errors": self.errors,
            "skipped": self.skipped,
            "passRate": round(self.pass_rate, 4),
            "durationMs": self.duration_ms,
            "messages": list(self.messages),
        }


@dataclass
class ScoreReport:
    """Overall score report produced by the scoring script."""

    script_name: str
    version: str
    pass_rate: float
    total_score: float
    generated_at: str
    modules: list = field(default_factory=list)

    @property
    def failed_count(self):
        return sum(m.failed + m.errors + m.skipped for m in self.modules)

    @property
    def all_passed(self):
        return self.failed_count == 0 and sum(m.total for m in self.modules) > 0

    def to_dict(self):
        return {
            "scriptName": self.script_name,
            "version": self.version,
            "passRate": round(self.pass_rate, 4),
            "totalScore": round(self.total_score, 2),
            "generatedAt": self.generated_at,
            "modules": [m.to_dict() for m in self.modules],
        }


def _ensure_import_paths():
    """Make project root and src directory importable for test modules."""
    for path in (_ROOT_DIR, _SRC_DIR):
        as_str = str(path)
        if as_str not in sys.path:
            sys.path.insert(0, as_str)


def discover_test_files(tests_dir=None):
    """Return a sorted list of test_*.py file names in tests_dir."""
    directory = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    if not directory.is_dir():
        return []
    return sorted(p.name for p in directory.glob("test_*.py") if p.is_file())


def _module_name(filename):
    stem = Path(filename).stem
    return stem[len("test_"):] if stem.startswith("test_") else stem


def run_module_tests(tests_dir, filename):
    """Run the tests of one file and return a ModuleResult."""
    tests_path = str(Path(tests_dir).resolve())
    result = ModuleResult(module=_module_name(filename))

    start = time.perf_counter()
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=tests_path,
        pattern=filename,
        top_level_dir=tests_path,
    )
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    outcome = runner.run(suite)
    result.duration_ms = int((time.perf_counter() - start) * 1000)

    result.total = outcome.testsRun
    result.failed = len(outcome.failures)
    result.errors = len(outcome.errors)
    result.skipped = len(outcome.skipped)
    result.passed = max(result.total - result.failed - result.errors - result.skipped, 0)

    for test, text in list(outcome.failures) + list(outcome.errors):
        last_line = text.strip().splitlines()[-1] if text.strip() else "unknown error"
        result.messages.append(f"{test.id()}: {last_line}")
    for test, reason in outcome.skipped:
        result.messages.append(f"{test.id()}: skipped ({reason})")
    return result


def generate_report(tests_dir=None):
    """Run all test modules and build a ScoreReport.

    The total score is the mean of module pass rates scaled to 0-100.
    """
    _ensure_import_paths()
    directory = Path(tests_dir) if tests_dir is not None else DEFAULT_TESTS_DIR
    modules = [run_module_tests(directory, name) for name in discover_test_files(directory)]

    if modules:
        pass_rate = sum(m.pass_rate for m in modules) / len(modules)
    else:
        pass_rate = 0.0

    return ScoreReport(
        script_name=SCRIPT_NAME,
        version=SCRIPT_VERSION,
        pass_rate=pass_rate,
        total_score=pass_rate * 100.0,
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        modules=modules,
    )


def format_report(report):
    """Return a human-readable text representation of the report."""
    lines = [
        f"Scoring script: {report.script_name} v{report.version}",
        f"Generated at:   {report.generated_at}",
        "",
        f"{'Module':<20}{'Total':>8}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Score':>10}",
        "-" * 62,
    ]
    for m in report.modules:
        lines.append(
            f"{m.module:<20}{m.total:>8}{m.passed:>8}{m.failed:>8}{m.errors:>8}"
            f"{m.pass_rate * 100:>9.2f}%"
        )
    if not report.modules:
        lines.append("(no test modules found)")
    lines.extend([
        "-" * 62,
        f"Overall pass rate: {report.pass_rate * 100:.2f}%",
        f"Total score:       {report.total_score:.2f} / 100",
    ])
    messages = [msg for m in report.modules for msg in m.messages]
    if messages:
        lines.append("")
        lines.append("Details:")
        lines.extend(f"  - {msg}" for msg in messages)
    return "\n".join(lines)
