"""Test execution and local score feedback.

Discovers the unit tests under the ``tests/`` directory, runs them, computes
per-module pass rates and scores, and writes a JSON score report.

Module mapping: a test module named ``test_<module>.py`` contributes to the
score of ``<module>``.
"""
import json
import os
import re
import sys
import unittest
import uuid
from datetime import datetime
from typing import Iterator, List, Optional, Tuple

import src  # noqa: F401  (sets up sys.path)
from src.platform_model import ModuleScore, ScoreReport, Submitter

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT_DIR, "src")
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")
TEST_PREFIX = "test_"


def _flatten(suite) -> Iterator[unittest.TestCase]:
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _module_name_for(test_module: str) -> str:
    base = test_module.split(".")[-1]
    if base.startswith(TEST_PREFIX):
        base = base[len(TEST_PREFIX):]
    return base


def _safe_identifier(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", text.strip())
    return cleaned or "anonymous"


def run_tests(verbosity: int = 1, stream=None) -> Tuple[List[ModuleScore], unittest.TestResult]:
    """Discover and run all tests in ``tests/``, returning per-module scores."""
    if stream is None:
        stream = sys.stdout
    if TESTS_DIR not in sys.path:
        sys.path.insert(0, TESTS_DIR)

    loader = unittest.TestLoader()
    if os.path.isdir(TESTS_DIR):
        suite = loader.discover(start_dir=TESTS_DIR, top_level_dir=TESTS_DIR)
    else:
        suite = unittest.TestSuite()

    runner = unittest.TextTestRunner(stream=stream, verbosity=verbosity)
    result = runner.run(suite)

    failed_ids = {test.id() for test, _ in result.failures + result.errors}

    counts = {}
    for test in _flatten(suite):
        module = _module_name_for(type(test).__module__)
        total, passed = counts.get(module, (0, 0))
        total += 1
        if test.id() not in failed_ids:
            passed += 1
        counts[module] = (total, passed)

    module_scores = [
        ModuleScore(module_name=name, total_tests=total, passed_tests=passed)
        for name, (total, passed) in sorted(counts.items())
    ]
    return module_scores, result


def build_report(
    module_scores: List[ModuleScore],
    submitter: Optional[Submitter] = None,
    output_dir: Optional[str] = None,
) -> ScoreReport:
    """Create a ScoreReport and write it as JSON to ``output_dir``."""
    submitter = submitter or Submitter()
    output_dir = output_dir or REPORTS_DIR
    generated_at = datetime.now()
    report_id = uuid.uuid4().hex

    os.makedirs(output_dir, exist_ok=True)
    file_name = "score_{}_{}_{}.json".format(
        _safe_identifier(submitter.employee_id),
        generated_at.strftime("%Y%m%d_%H%M%S"),
        report_id[:8],
    )
    output_path = os.path.join(output_dir, file_name)

    report = ScoreReport(
        report_id=report_id,
        generated_at=generated_at,
        module_scores=list(module_scores),
        output_path=output_path,
    )

    payload = report.to_dict()
    payload["submitter"] = {
        "employeeId": submitter.employee_id,
        "name": submitter.name,
    }
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return report


def print_score_table(module_scores: List[ModuleScore], total_score: float, stream=None) -> None:
    if stream is None:
        stream = sys.stdout
    header = f"{'Module':<20}{'Total':>8}{'Passed':>8}{'PassRate':>10}{'Score':>10}"
    print(header, file=stream)
    print("-" * len(header), file=stream)
    for ms in module_scores:
        print(
            f"{ms.module_name:<20}{ms.total_tests:>8}{ms.passed_tests:>8}"
            f"{ms.pass_rate * 100:>9.2f}%{ms.score:>10.2f}",
            file=stream,
        )
    print("-" * len(header), file=stream)
    print(f"{'TOTAL SCORE':<20}{'':>8}{'':>8}{'':>10}{total_score:>10.2f}", file=stream)
