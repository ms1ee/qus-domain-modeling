"""Local score feedback: computes per-module pass rates and a total score."""

import io
import json
import os
import sys
import unittest
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def _module_name(file_name: str) -> str:
    return file_name[len("test_"):-len(".py")] if file_name.startswith("test_") else file_name[:-3]


def score_module(tests_dir: str, file_name: str) -> dict:
    """Run one test file and return its statistics."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=file_name, top_level_dir=tests_dir)
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=0)
    result = runner.run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    skipped = len(result.skipped)
    passed = max(total - failed - skipped, 0)
    pass_rate = (passed / total) if total else 0.0
    return {
        "module": _module_name(file_name),
        "file": file_name,
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round(pass_rate, 4),
        "score": round(pass_rate * 100, 2),
    }


def build_report(tests_dir: str = TESTS_DIR) -> dict:
    """Score every test_*.py file in ``tests_dir``.

    Each module carries equal weight; the total score is the average of the
    module scores on a 0-100 scale.
    """
    modules = []
    if os.path.isdir(tests_dir):
        for file_name in sorted(os.listdir(tests_dir)):
            if file_name.startswith("test_") and file_name.endswith(".py"):
                modules.append(score_module(tests_dir, file_name))

    total_score = (
        round(sum(m["score"] for m in modules) / len(modules), 2) if modules else 0.0
    )
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "modules": modules,
        "total_score": total_score,
    }


def format_report(report: dict, identity: dict = None) -> str:
    lines = ["=" * 60, "Local Score Report", "=" * 60]
    if identity:
        for key, value in identity.items():
            if value is not None:
                lines.append(f"{key}: {value}")
    lines.append(f"generated_at: {report['generated_at']}")
    lines.append("-" * 60)
    lines.append(f"{'module':<24}{'passed':>8}{'total':>8}{'rate':>10}{'score':>10}")
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}{m['passed']:>8}{m['total']:>8}"
            f"{m['pass_rate'] * 100:>9.2f}%{m['score']:>10.2f}"
        )
    if not report["modules"]:
        lines.append("No test modules found.")
    lines.append("-" * 60)
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)


def save_report(report: dict, path: str, identity: dict = None) -> None:
    payload = {"identity": identity or {}, **report}
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    report = build_report()
    print(format_report(report))
