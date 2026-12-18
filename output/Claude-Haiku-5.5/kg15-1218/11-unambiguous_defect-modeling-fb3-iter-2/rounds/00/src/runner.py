"""Discovers per-module unit tests in the tests/ directory and records results."""
import os
import time
import traceback
import unittest
from typing import Dict, List

from .models import TestResult as ModuleTestResult

TEST_FILE_PREFIX = "test_"
TEST_FILE_SUFFIX = ".py"


class _RecordingResult(unittest.TestResult):
    """unittest result collector that stores a TestResult record per test."""

    def __init__(self, module_name: str, records: List[ModuleTestResult]):
        super().__init__()
        self._module_name = module_name
        self._records = records
        self._started = 0.0

    def startTest(self, test):
        super().startTest(test)
        self._started = time.perf_counter()

    def _duration_ms(self) -> float:
        return round((time.perf_counter() - self._started) * 1000.0, 3)

    def _record(self, test, passed: bool, message: str = "") -> None:
        self._records.append(
            ModuleTestResult(
                testName=test.id(),
                moduleName=self._module_name,
                passed=passed,
                errorMessage=message,
                durationMs=self._duration_ms(),
            )
        )

    @staticmethod
    def _format_exc(err) -> str:
        return "".join(traceback.format_exception_only(err[0], err[1])).strip()

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, False, self._format_exc(err))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, False, self._format_exc(err))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, False, f"skipped: {reason}")


def discover_test_files(tests_dir: str) -> List[str]:
    """Return sorted test file names (test_*.py) found in tests_dir."""
    if not os.path.isdir(tests_dir):
        return []
    return sorted(
        f
        for f in os.listdir(tests_dir)
        if f.startswith(TEST_FILE_PREFIX) and f.endswith(TEST_FILE_SUFFIX)
    )


def module_name_from_file(filename: str) -> str:
    """Map a test file name such as test_utils.py to module name 'utils'."""
    stem = filename[: -len(TEST_FILE_SUFFIX)]
    return stem[len(TEST_FILE_PREFIX):]


def run_module_tests(tests_dir: str, filename: str) -> List[ModuleTestResult]:
    """Load and run the tests of a single test file, returning per-test records."""
    records: List[ModuleTestResult] = []
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern=filename, top_level_dir=tests_dir)
    result = _RecordingResult(module_name_from_file(filename), records)
    suite.run(result)
    return records


def run_all_tests(tests_dir: str) -> Dict[str, List[ModuleTestResult]]:
    """Run all module test files and return {module_name: [TestResult, ...]}."""
    results: Dict[str, List[ModuleTestResult]] = {}
    for filename in discover_test_files(tests_dir):
        results[module_name_from_file(filename)] = run_module_tests(tests_dir, filename)
    return results
