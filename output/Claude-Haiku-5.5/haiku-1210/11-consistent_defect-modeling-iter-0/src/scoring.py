"""Local scoring utilities.

Runs the unit tests in the ``tests/`` directory, groups the outcomes by
Data Processing Module, computes pass rates and scores, and renders a
score report in text or JSON format.

This module uses only the standard library and does not import other
modules of the platform, so it can also be loaded directly.
"""

import io
import json
import os
import sys
import unittest
from dataclasses import asdict, dataclass, field
from datetime import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS_DIR = os.path.join(ROOT_DIR, "tests")

TOTAL_SCORE = 100.0

# (module name, keywords used to match test ids; first match wins)
MODULES = (
    ("NumericComparator", ("compare_numbers", "comparator", "compare")),
    ("ConditionalFilter", ("filter_data", "filter")),
    ("DynamicAdderGenerator", ("create_adder", "adder")),
    ("UniqueListExtractor", ("extract_unique", "unique")),
    ("RecursiveReplacer", ("recursive_replace", "recursive")),
    ("BatchMapperReplacer", ("batch_map_replace", "batch_map", "batch")),
)

OUTPUT_FORMATS = ("text", "json")


@dataclass
class ModuleScore:
    moduleName: str
    totalTests: int
    passedTests: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: str
    outputFormat: str
    employeeId: str = ""
    name: str = ""
    modules: list = field(default_factory=list)


def load_test_suite(tests_dir=None):
    """Discover and return the unittest suite located in ``tests_dir``."""
    tests_dir = os.path.abspath(tests_dir or TESTS_DIR)
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)
    if not os.path.isdir(tests_dir):
        return unittest.TestSuite()
    loader = unittest.TestLoader()
    return loader.discover(start_dir=tests_dir, pattern="test*.py", top_level_dir=tests_dir)


def iter_tests(suite):
    """Yield every individual test case contained in ``suite``."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def run_tests(tests_dir=None, verbosity=0, stream=None):
    """Run the unit tests and return the unittest result object."""
    suite = load_test_suite(tests_dir)
    runner = unittest.TextTestRunner(stream=stream or io.StringIO(), verbosity=verbosity)
    return runner.run(suite)


def collect_test_outcomes(tests_dir=None):
    """Run all tests and return a list of (test_id, passed) tuples."""
    suite = load_test_suite(tests_dir)
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    not_passed = {
        test.id() for test, _ in result.failures + result.errors + result.skipped
    }
    outcomes = []
    for test in iter_tests(suite):
        test_id = test.id()
        outcomes.append((test_id, test_id not in not_passed))
    return outcomes


def compute_module_scores(outcomes):
    """Group test outcomes by module and compute pass rates and scores.

    Each module receives an equal share of the total score (100 / number of
    modules), multiplied by its pass rate. Tests that match no module are
    ignored.
    """
    counts = {name: [0, 0] for name, _ in MODULES}
    for test_id, passed in outcomes:
        lowered = test_id.lower()
        for name, keywords in MODULES:
            if any(keyword in lowered for keyword in keywords):
                counts[name][0] += 1
                if passed:
                    counts[name][1] += 1
                break

    weight = TOTAL_SCORE / len(MODULES)
    scores = []
    for name, _ in MODULES:
        total, passed = counts[name]
        rate = passed / total if total else 0.0
        scores.append(
            ModuleScore(
                moduleName=name,
                totalTests=total,
                passedTests=passed,
                passRate=round(rate, 4),
                score=round(rate * weight, 2),
            )
        )
    return scores


def run_scoring(employee_id="", name="", output_format="text", tests_dir=None):
    """Run the tests, compute the scores and return a ScoreReport."""
    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"output_format must be one of {OUTPUT_FORMATS}")
    outcomes = collect_test_outcomes(tests_dir)
    modules = compute_module_scores(outcomes)
    total = round(sum(module.score for module in modules), 2)
    return ScoreReport(
        totalScore=total,
        generatedAt=datetime.now().isoformat(timespec="seconds"),
        outputFormat=output_format,
        employeeId=employee_id or "",
        name=name or "",
        modules=modules,
    )


def render_report(report):
    """Render a ScoreReport as a string in its configured output format."""
    if report.outputFormat == "json":
        return json.dumps(asdict(report), indent=2, ensure_ascii=False) + "\n"

    header = f"{'Module':<26}{'Passed':>8}{'Total':>8}{'PassRate':>10}{'Score':>8}"
    lines = [
        "Scoring Report",
        f"Generated at : {report.generatedAt}",
        f"Employee ID  : {report.employeeId or '-'}",
        f"Name         : {report.name or '-'}",
        "",
        header,
        "-" * len(header),
    ]
    for module in report.modules:
        lines.append(
            f"{module.moduleName:<26}{module.passedTests:>8}{module.totalTests:>8}"
            f"{module.passRate * 100:>9.2f}%{module.score:>8.2f}"
        )
    lines += ["", f"Total score: {report.totalScore:.2f} / {TOTAL_SCORE:.0f}", ""]
    return "\n".join(lines)


def write_report(report, path):
    """Write the rendered report to ``path``, creating parent directories."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(render_report(report))
    return path
