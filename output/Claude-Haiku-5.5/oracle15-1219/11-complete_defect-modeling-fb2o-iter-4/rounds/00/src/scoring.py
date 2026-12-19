"""Local scoring script: runs per-module unit tests and computes scores."""

import datetime
import io
import os
import sys
import unittest

from config import (
    FUNCTION_NAMES,
    MAX_TOTAL_SCORE,
    PLATFORM_NAME,
    PLATFORM_VERSION,
    TESTS_DIR,
)
from models import ModuleScore, Platform, ScoreReport, User

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _test_file_name(module_name):
    return f"test_{module_name}.py"


def run_module_tests(module_name, tests_dir=TESTS_DIR, max_score=None):
    """Run the unit tests for one processing module and compute its score.

    Missing test files or test suites yield a pass rate of 0.
    """
    if max_score is None:
        max_score = MAX_TOTAL_SCORE / len(FUNCTION_NAMES)

    pattern = _test_file_name(module_name)
    if not os.path.isfile(os.path.join(tests_dir, pattern)):
        return ModuleScore(module_name, 0.0, 0.0, 0, 0)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=pattern, top_level_dir=tests_dir)
    total = suite.countTestCases()
    if total == 0:
        return ModuleScore(module_name, 0.0, 0.0, 0, 0)

    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)
    failed = len(result.failures) + len(result.errors)
    passed = max(0, result.testsRun - failed - len(result.skipped))
    pass_rate = passed / total if total else 0.0
    score = round(pass_rate * max_score, 2)
    return ModuleScore(module_name, pass_rate, score, total, passed)


def run_scoring(user=None, output_format="text", output_path=None, tests_dir=TESTS_DIR):
    """Run scoring for all modules and produce a ScoreReport.

    Args:
        user: User identity to record in the report.
        output_format: "text" or "json".
        output_path: optional file path to write the report to.

    Returns:
        ScoreReport instance.
    """
    if output_format not in ("text", "json"):
        raise ValueError("output_format must be 'text' or 'json'")
    user = user or User()
    max_score = MAX_TOTAL_SCORE / len(FUNCTION_NAMES)
    modules = [run_module_tests(name, tests_dir, max_score) for name in FUNCTION_NAMES]
    total = sum(m.score for m in modules)
    report = ScoreReport(
        total_score=round(total, 2),
        generated_at=datetime.datetime.now(),
        output_format=output_format,
        user=user,
        platform=Platform(PLATFORM_NAME, PLATFORM_VERSION),
        modules=modules,
    )
    if output_path:
        content = report.to_json() if output_format == "json" else report.to_text()
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(content + "\n")
    return report
