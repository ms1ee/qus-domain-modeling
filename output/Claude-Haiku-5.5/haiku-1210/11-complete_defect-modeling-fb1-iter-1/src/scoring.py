"""Local scoring: runs unit tests per functional module and produces score reports."""

import datetime
import io
import json
import os
import sys
import unittest
from dataclasses import dataclass, field, asdict

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SRC_DIR)
TESTS_DIR = os.path.join(ROOT_DIR, "tests")
REPORTS_DIR = os.path.join(ROOT_DIR, "reports")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


@dataclass(frozen=True)
class FunctionalModule:
    name: str
    module_type: str
    description: str
    test_file: str


FUNCTIONAL_MODULES = (
    FunctionalModule("compare_numbers", "Data Processing", "Numeric Comparator", "test_compare_numbers.py"),
    FunctionalModule("filter_data", "Data Processing", "Conditional Filter", "test_filter_data.py"),
    FunctionalModule("create_adder", "Data Processing", "Dynamic Adder Generator", "test_create_adder.py"),
    FunctionalModule("extract_unique", "Data Processing", "Unique List Extractor", "test_extract_unique.py"),
    FunctionalModule("recursive_replace", "Data Processing", "Recursive Replacer", "test_recursive_replace.py"),
    FunctionalModule("batch_map_replace", "Data Processing", "Batch Mapper & Replacer", "test_batch_map_replace.py"),
)


@dataclass
class ExecutionRun:
    timestamp: str
    identity_tag: str
    command: str


@dataclass
class ModuleScore:
    module_name: str
    module_type: str
    description: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    note: str = ""


@dataclass
class ScoreReport:
    module_scores: list
    total_score: float
    generated_at: str
    execution: ExecutionRun

    def to_dict(self):
        return {
            "total_score": self.total_score,
            "generated_at": self.generated_at,
            "execution": asdict(self.execution),
            "module_scores": [asdict(score) for score in self.module_scores],
        }


def evaluate_module(module):
    """Run the unit tests of one functional module and compute its ModuleScore."""
    path = os.path.join(TESTS_DIR, module.test_file)
    if not os.path.isfile(path):
        return ModuleScore(module.name, module.module_type, module.description,
                           0, 0, 0.0, 0.0, note="missing test file: " + module.test_file)

    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=TESTS_DIR, pattern=module.test_file, top_level_dir=TESTS_DIR)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=0).run(suite)

    total = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = max(total - failed, 0)
    pass_rate = (passed / total) if total else 0.0
    score = round(pass_rate * 100.0, 2)
    note = "" if total else "no test cases found"
    return ModuleScore(module.name, module.module_type, module.description,
                       total, passed, round(pass_rate, 4), score, note=note)


def compute_total_score(module_scores):
    """Equal-weight average of module scores, rounded to two decimals."""
    if not module_scores:
        return 0.0
    return round(sum(s.score for s in module_scores) / len(module_scores), 2)


def build_report(identity_tag, command):
    """Evaluate all functional modules and build a ScoreReport (does not write files)."""
    now = datetime.datetime.now()
    scores = [evaluate_module(module) for module in FUNCTIONAL_MODULES]
    return ScoreReport(
        module_scores=scores,
        total_score=compute_total_score(scores),
        generated_at=now.isoformat(timespec="seconds"),
        execution=ExecutionRun(timestamp=now.isoformat(timespec="seconds"),
                               identity_tag=identity_tag, command=command),
    )


def write_report(report, output_dir=REPORTS_DIR):
    """Persist the report as JSON and return the file path."""
    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_tag = "".join(c if c.isalnum() or c in "-_" else "_" for c in report.execution.identity_tag)
    path = os.path.join(output_dir, "score_{}_{}.json".format(safe_tag, stamp))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def format_report(report):
    """Return a human-readable text table of the report."""
    lines = []
    lines.append("=" * 78)
    lines.append("Score Report  identity: {}  generated: {}".format(
        report.execution.identity_tag, report.generated_at))
    lines.append("=" * 78)
    lines.append("{:<22} {:<26} {:>7} {:>7} {:>9} {:>8}".format(
        "Module", "Description", "Total", "Passed", "PassRate", "Score"))
    lines.append("-" * 78)
    for s in report.module_scores:
        lines.append("{:<22} {:<26} {:>7} {:>7} {:>8.2f}% {:>8.2f}".format(
            s.module_name, s.description[:26], s.total_tests, s.passed_tests,
            s.pass_rate * 100, s.score))
        if s.note:
            lines.append("    note: " + s.note)
    lines.append("-" * 78)
    lines.append("Total score: {:.2f} / 100".format(report.total_score))
    return "\n".join(lines)


def run_scoring(identity_tag="anonymous", command="score", output_dir=REPORTS_DIR):
    """Compute the score report, write it to disk and return (report, path)."""
    report = build_report(identity_tag, command)
    path = write_report(report, output_dir)
    return report, path
