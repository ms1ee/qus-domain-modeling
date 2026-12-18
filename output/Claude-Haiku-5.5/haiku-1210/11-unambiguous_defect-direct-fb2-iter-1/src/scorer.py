"""Local scoring: runs the unit tests and computes per-module pass rates and scores.

Each test module ``test_<name>.py`` in the tests directory is treated as one
functional module. Every module receives an equal share of the 100-point total,
multiplied by its pass rate.
"""

import collections
import unittest

MAX_SCORE = 100.0


class _ScoreResult(unittest.TestResult):
    """TestResult that groups outcomes by test module."""

    def __init__(self):
        super().__init__()
        self.groups = collections.OrderedDict()

    @staticmethod
    def _module_label(test):
        test_id = test.id()
        # Error holders have ids like "setUpClass (test_utils.TestX)".
        if "(" in test_id and test_id.endswith(")"):
            test_id = test_id[test_id.index("(") + 1:-1]
        module_name = test_id.split(".")[0] or "unknown"
        if module_name.startswith("test_"):
            return module_name[len("test_"):]
        return module_name

    def _counts(self, test):
        label = self._module_label(test)
        if label not in self.groups:
            self.groups[label] = {"passed": 0, "failed": 0, "skipped": 0}
        return self.groups[label]

    def addSuccess(self, test):
        super().addSuccess(test)
        self._counts(test)["passed"] += 1

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._counts(test)["failed"] += 1

    def addError(self, test, err):
        super().addError(test, err)
        self._counts(test)["failed"] += 1

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._counts(test)["skipped"] += 1

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self._counts(test)["passed"] += 1

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self._counts(test)["failed"] += 1


def run_scoring(tests_dir):
    """Discover and run tests in ``tests_dir`` and return a scoring report dict."""
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)
    result = _ScoreResult()
    suite.run(result)

    modules = []
    num_modules = len(result.groups)
    weight = MAX_SCORE / num_modules if num_modules else 0.0
    total_score = 0.0
    for label, counts in result.groups.items():
        total = counts["passed"] + counts["failed"] + counts["skipped"]
        pass_rate = counts["passed"] / total if total else 0.0
        score = round(pass_rate * weight, 2)
        total_score += score
        modules.append({
            "module": label,
            "total": total,
            "passed": counts["passed"],
            "failed": counts["failed"],
            "skipped": counts["skipped"],
            "pass_rate": round(pass_rate * 100, 2),
            "score": score,
            "max_score": round(weight, 2),
        })

    total_tests = result.testsRun
    failed_total = len(result.failures) + len(result.errors)
    return {
        "modules": modules,
        "total_score": round(total_score, 2),
        "max_score": MAX_SCORE,
        "tests_run": total_tests,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "all_passed": failed_total == 0 and result.wasSuccessful(),
    }


def format_report(report, identity=None):
    """Return a human-readable text representation of a scoring report."""
    lines = []
    lines.append("=" * 64)
    lines.append("SCORE REPORT")
    if identity:
        for key, value in identity.items():
            if value:
                lines.append(f"{key}: {value}")
    lines.append("-" * 64)
    lines.append(f"{'Module':<24}{'Tests':>7}{'Pass':>7}{'Fail':>7}{'Rate%':>9}{'Score':>9}")
    for m in report["modules"]:
        lines.append(
            f"{m['module']:<24}{m['total']:>7}{m['passed']:>7}{m['failed']:>7}"
            f"{m['pass_rate']:>9.2f}{m['score']:>9.2f}"
        )
    lines.append("-" * 64)
    lines.append(f"Tests run: {report['tests_run']}  Failures: {report['failures']}  Errors: {report['errors']}")
    lines.append(f"TOTAL SCORE: {report['total_score']:.2f} / {report['max_score']:.0f}")
    lines.append("=" * 64)
    return "\n".join(lines)
