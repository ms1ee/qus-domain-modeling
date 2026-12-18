"""Local scoring module.

Runs the unit tests of each functional module, computes per-module pass rates
and scores, and produces a total score. Results can be printed as a text table
and/or written as a JSON report.
"""

import datetime
import io
import json
import sys
import unittest
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent
TESTS_DIR = PROJECT_ROOT / "tests"

# Functional modules to be scored. Each module "<name>" is verified by
# tests/test_<name>.py.
MODULES = ["utils"]

OUTPUT_FORMAT = "json/text"


def ensure_src_on_path() -> None:
    """Make modules under src/ importable."""
    src = str(SRC_DIR)
    if src not in sys.path:
        sys.path.insert(0, src)


@dataclass
class ModuleScore:
    """Score details for a single functional module."""
    moduleName: str
    testsRun: int
    passed: int
    failed: int
    skipped: int
    passRate: float
    score: float
    note: str = ""


def run_module_tests(module_name: str, tests_dir: Path = TESTS_DIR) -> ModuleScore:
    """Run the tests for one module and compute its pass rate and score."""
    ensure_src_on_path()
    test_file = Path(tests_dir) / f"test_{module_name}.py"
    if not test_file.exists():
        return ModuleScore(
            moduleName=module_name, testsRun=0, passed=0, failed=0, skipped=0,
            passRate=0.0, score=0.0, note=f"test file not found: {test_file.name}",
        )

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=test_file.name,
        top_level_dir=str(tests_dir),
    )
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total) if total else 0.0
    return ModuleScore(
        moduleName=module_name,
        testsRun=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        passRate=round(pass_rate, 4),
        score=round(pass_rate * 100.0, 2),
        note="" if total else "no tests were collected",
    )


def compute_report(
    tests_dir: Path = TESTS_DIR,
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    modules: Optional[list] = None,
) -> dict:
    """Compute the score report for all modules."""
    module_names = modules if modules is not None else MODULES
    module_scores = [run_module_tests(m, tests_dir) for m in module_names]
    total_score = (
        round(sum(ms.score for ms in module_scores) / len(module_scores), 2)
        if module_scores else 0.0
    )
    return {
        "generatedAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "employeeId": employee_id,
        "name": name,
        "totalScore": total_score,
        "outputFormat": OUTPUT_FORMAT,
        "modules": [asdict(ms) for ms in module_scores],
    }


def format_report(report: dict) -> str:
    """Render a score report as a human-readable text table."""
    lines = []
    lines.append("=" * 72)
    lines.append("SCORE REPORT")
    lines.append(f"Generated at : {report['generatedAt']}")
    lines.append(f"Employee ID  : {report.get('employeeId') or '-'}")
    lines.append(f"Name         : {report.get('name') or '-'}")
    lines.append("-" * 72)
    header = f"{'Module':<16}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Skipped':>9}{'PassRate':>10}{'Score':>9}"
    lines.append(header)
    lines.append("-" * 72)
    for m in report["modules"]:
        lines.append(
            f"{m['moduleName']:<16}{m['testsRun']:>7}{m['passed']:>8}{m['failed']:>8}"
            f"{m['skipped']:>9}{m['passRate'] * 100:>9.2f}%{m['score']:>9.2f}"
        )
        if m.get("note"):
            lines.append(f"  note: {m['note']}")
    lines.append("-" * 72)
    lines.append(f"Total score  : {report['totalScore']:.2f} / 100")
    lines.append("=" * 72)
    return "\n".join(lines)


def write_report_json(report: dict, output_path: str) -> Path:
    """Write the report as JSON to ``output_path`` and return the path."""
    path = Path(output_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    return path


def run_scoring(
    tests_dir: Path = TESTS_DIR,
    employee_id: Optional[str] = None,
    name: Optional[str] = None,
    output: Optional[str] = None,
) -> dict:
    """Compute the report, print it, and optionally save it as JSON."""
    report = compute_report(tests_dir=tests_dir, employee_id=employee_id, name=name)
    print(format_report(report))
    if output:
        saved = write_report_json(report, output)
        print(f"JSON report saved to: {saved}")
    return report
