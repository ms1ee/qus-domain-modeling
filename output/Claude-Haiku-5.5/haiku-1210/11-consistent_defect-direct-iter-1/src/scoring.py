"""Local score feedback: runs unit tests per module and computes pass rates."""

import io
import os
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

# Functional modules and their test file keys (tests/test_<key>.py).
MODULES = [
    ("comparator", "Numeric Comparator"),
    ("filtering", "Conditional Filter"),
    ("adder", "Dynamic Adder Generator"),
    ("unique", "Unique List Extractor"),
    ("replace", "Recursive Replacer & Batch Mapper"),
]


def _ensure_path():
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)


def score_module(key, label, tests_dir=TESTS_DIR):
    """Run the tests for one module and return its statistics."""
    _ensure_path()
    filename = f"test_{key}.py"
    result_info = {
        "key": key,
        "label": label,
        "test_file": filename,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "pass_rate": 0.0,
        "missing": False,
    }
    if not os.path.isfile(os.path.join(tests_dir, filename)):
        result_info["missing"] = True
        return result_info

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir)
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    outcome = runner.run(suite)

    total = outcome.testsRun
    failed = len(outcome.failures)
    errors = len(outcome.errors)
    skipped = len(outcome.skipped)
    passed = max(total - failed - errors - skipped, 0)

    result_info.update(
        total=total,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        pass_rate=(passed / total) if total else 0.0,
    )
    return result_info


def compute_scores(tests_dir=TESTS_DIR):
    """Compute per-module results and the total score (0-100).

    The total score is the mean of module pass rates, so each module has equal weight.
    """
    modules = [score_module(key, label, tests_dir) for key, label in MODULES]
    if modules:
        total_score = round(sum(m["pass_rate"] for m in modules) / len(modules) * 100, 2)
    else:
        total_score = 0.0
    return {"modules": modules, "total_score": total_score}


def format_report(identity, scores):
    """Return a human-readable text report."""
    lines = []
    lines.append("=" * 60)
    lines.append("Score Report")
    lines.append(f"User ID : {identity.get('user_id', 'anonymous')}")
    lines.append(f"Name    : {identity.get('name', 'unknown')}")
    lines.append("=" * 60)
    lines.append(f"{'Module':<36}{'Pass':>6}{'Total':>7}{'Rate':>9}")
    lines.append("-" * 60)
    for m in scores["modules"]:
        note = " (missing tests)" if m["missing"] else ""
        lines.append(
            f"{m['label']:<36}{m['passed']:>6}{m['total']:>7}{m['pass_rate'] * 100:>8.1f}%{note}"
        )
        if m["failed"] or m["errors"]:
            lines.append(f"    failures={m['failed']} errors={m['errors']}")
    lines.append("-" * 60)
    lines.append(f"Total score: {scores['total_score']:.2f} / 100")
    lines.append("=" * 60)
    return "\n".join(lines)
