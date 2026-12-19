"""Local scoring: runs unit tests and computes per-module pass rates and scores."""

import os
import unittest

from models import ModuleScore, UnitTestResult

# (module display name, test module name without .py under tests/)
MODULE_TEST_MAP = [
    ("NumericComparator", "test_numeric_comparator"),
    ("ConditionalFilter", "test_conditional_filter"),
    ("DynamicAdderGenerator", "test_dynamic_adder"),
    ("UniqueListExtractor", "test_unique_extractor"),
    ("RecursiveReplacer", "test_recursive_replacer"),
    ("BatchMapperReplacer", "test_batch_mapper"),
]

TOTAL_SCORE = 100.0


def _flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _flatten(item)
        else:
            yield item


def _classify_scenario(test_id):
    lowered = test_id.lower()
    if "boundary" in lowered or "edge" in lowered:
        return "boundary"
    if any(key in lowered for key in ("error", "invalid", "exception", "raises", "abnormal", "bad")):
        return "abnormal"
    return "normal"


def run_unit_tests(tests_dir):
    """Discover and run all unit tests in ``tests_dir``.

    Returns a list of UnitTestResult objects (empty if no tests directory).
    """
    if not os.path.isdir(tests_dir):
        return []

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, top_level_dir=tests_dir)
    all_tests = [t for t in _flatten(suite)]

    result = unittest.TestResult()
    suite.run(result)

    failed_ids = {t.id() for t, _ in result.failures}
    failed_ids.update(t.id() for t, _ in result.errors)
    skipped_ids = {t.id() for t, _ in result.skipped}
    expected_fail_ids = {t.id() for t, _ in result.expectedFailures}

    results = []
    for test in all_tests:
        test_id = test.id()
        passed = not (
            test_id in failed_ids
            or test_id in skipped_ids
            or test_id in expected_fail_ids
        )
        results.append(
            UnitTestResult(
                testName=test_id,
                scenarioType=_classify_scenario(test_id),
                passed=passed,
            )
        )
    return results


def calculate_scores(tests_dir):
    """Compute module scores.

    Returns:
        (list of ModuleScore, total score float, list of UnitTestResult)
    """
    results = run_unit_tests(tests_dir)
    points_per_module = TOTAL_SCORE / len(MODULE_TEST_MAP)

    module_scores = []
    for module_name, prefix in MODULE_TEST_MAP:
        owned = [r for r in results if r.testName.split(".")[0] == prefix]
        total = len(owned)
        passed = sum(1 for r in owned if r.passed)
        pass_rate = passed / total if total else 0.0
        module_scores.append(
            ModuleScore(
                moduleName=module_name,
                passRate=round(pass_rate, 4),
                score=round(pass_rate * points_per_module, 2),
            )
        )

    total_score = round(sum(m.score for m in module_scores), 2)
    return module_scores, total_score, results
