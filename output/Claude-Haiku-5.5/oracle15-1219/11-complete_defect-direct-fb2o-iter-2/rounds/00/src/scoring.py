"""Local scoring: runs per-module unit tests and reports pass rates and total score."""

import io
import json
import unittest
from pathlib import Path

MODULES = [
    "comparator",
    "filters",
    "adders",
    "unique",
    "replacer",
    "mapper",
]


def score_module(tests_dir: Path, module: str) -> dict:
    """Run tests/test_<module>.py and compute its pass rate."""
    test_file = tests_dir / f"test_{module}.py"
    if not test_file.exists():
        return {"module": module, "total": 0, "passed": 0, "failed": 0,
                "pass_rate": 0.0, "score": 0.0, "note": "test file missing"}

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(tests_dir),
        pattern=f"test_{module}.py",
        top_level_dir=str(tests_dir),
    )
    total = suite.countTestCases()
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    pass_rate = passed / total if total else 0.0
    return {
        "module": module,
        "total": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
        "note": "",
    }


def run_scoring(tests_dir: Path, employee_id: str = "", name: str = "",
                output: str = "") -> dict:
    """Score all modules, print a report, and optionally write JSON to ``output``."""
    details = [score_module(tests_dir, m) for m in MODULES]
    total_score = round(sum(d["score"] for d in details) / len(details), 2) if details else 0.0

    report = {
        "employee_id": employee_id,
        "name": name,
        "modules": details,
        "total_score": total_score,
    }

    print("=== Local Score Report ===")
    print(f"Employee ID: {employee_id or '-'}")
    print(f"Name       : {name or '-'}")
    print(f"{'Module':<12}{'Passed':>8}{'Total':>8}{'Pass Rate':>12}{'Score':>10}")
    for d in details:
        note = f"  ({d['note']})" if d["note"] else ""
        print(f"{d['module']:<12}{d['passed']:>8}{d['total']:>8}"
              f"{d['pass_rate'] * 100:>11.2f}%{d['score']:>10.2f}{note}")
    print(f"Total score: {total_score:.2f} / 100")

    if output:
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report written to {out_path}")

    return report
