"""Local scoring script.

Runs the unit tests stored in the tests/ directory module by module,
computes per-module pass rates and scores, and produces a score report
in text or JSON format. Optional user identity is included in the report.
"""

from __future__ import annotations

import datetime as _dt
import io
import json
import os
import sys
import unittest
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Tuple

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
TESTS_DIR = os.path.join(PROJECT_ROOT, "tests")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

TOTAL_POINTS = 100.0

# (module key, display name, test file name)
MODULES: Tuple[Tuple[str, str, str], ...] = (
    ("numeric_comparator", "Numeric Comparator", "test_numeric_comparator.py"),
    ("conditional_filter", "Conditional Filter", "test_conditional_filter.py"),
    ("dynamic_adder", "Dynamic Adder Generator", "test_dynamic_adder.py"),
    ("unique_extractor", "Unique List Extractor", "test_unique_extractor.py"),
    ("recursive_replacer", "Recursive Replacer", "test_recursive_replacer.py"),
    ("batch_mapper", "Batch Mapper & Replacer", "test_batch_mapper.py"),
)

OUTPUT_FORMATS = ("text", "json")


@dataclass
class UserIdentity:
    """Identity of the person submitting the results."""

    employee_id: str = ""
    name: str = ""


@dataclass
class ModuleScore:
    """Test statistics and score for one functional module."""

    module_key: str
    module_name: str
    test_file: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    pass_rate: float
    score: float
    note: str = ""


@dataclass
class ScoreReport:
    """Aggregated score report."""

    module_scores: List[ModuleScore] = field(default_factory=list)
    total_score: float = 0.0
    generated_at: _dt.datetime = field(default_factory=_dt.datetime.now)
    output_format: str = "text"
    identity: Optional[UserIdentity] = None
    script_name: str = "scoring.py"

    def to_dict(self) -> dict:
        return {
            "script_name": self.script_name,
            "generated_at": self.generated_at.isoformat(timespec="seconds"),
            "identity": asdict(self.identity) if self.identity else None,
            "total_score": self.total_score,
            "modules": [asdict(m) for m in self.module_scores],
        }

    def to_text(self) -> str:
        lines = []
        lines.append("=" * 64)
        lines.append("Score Report")
        lines.append("=" * 64)
        lines.append(f"Script        : {self.script_name}")
        lines.append(f"Generated at  : {self.generated_at.isoformat(timespec='seconds')}")
        if self.identity is not None:
            lines.append(f"Employee ID   : {self.identity.employee_id or 'N/A'}")
            lines.append(f"Name          : {self.identity.name or 'N/A'}")
        lines.append("-" * 64)
        header = f"{'Module':<28}{'Cases':>7}{'Passed':>8}{'Rate':>9}{'Score':>10}"
        lines.append(header)
        lines.append("-" * 64)
        for m in self.module_scores:
            lines.append(
                f"{m.module_name:<28}{m.total_cases:>7}{m.passed_cases:>8}"
                f"{m.pass_rate * 100:>8.1f}%{m.score:>10.2f}"
            )
            if m.note:
                lines.append(f"    note: {m.note}")
        lines.append("-" * 64)
        lines.append(f"{'Total score':<52}{self.total_score:>12.2f}")
        lines.append("=" * 64)
        return "\n".join(lines)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    def render(self) -> str:
        if self.output_format == "json":
            return self.to_json()
        return self.to_text()


class ScoringScript:
    """Runs module tests and produces a ScoreReport."""

    script_name = "scoring.py"

    def __init__(
        self,
        identity: Optional[UserIdentity] = None,
        output_format: str = "text",
        test_dir: str = TESTS_DIR,
    ) -> None:
        if output_format not in OUTPUT_FORMATS:
            raise ValueError(
                f"output_format must be one of {OUTPUT_FORMATS}, got {output_format!r}"
            )
        self.identity = identity
        self.output_format = output_format
        self.test_dir = test_dir

    def run_module_tests(self, test_file: str) -> Tuple[int, int, int, str]:
        """Run tests for one file.

        Returns:
            (total_cases, passed_cases, failed_cases, note)
        """
        path = os.path.join(self.test_dir, test_file)
        if not os.path.isfile(path):
            return 0, 0, 0, f"test file not found: {test_file}"

        loader = unittest.TestLoader()
        suite = loader.discover(
            start_dir=self.test_dir,
            pattern=test_file,
            top_level_dir=self.test_dir,
        )
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0)
        result = runner.run(suite)

        total = result.testsRun
        failed = len(result.failures) + len(result.errors)
        skipped = len(result.skipped)
        passed = max(total - failed - skipped, 0)
        note = ""
        if skipped:
            note = f"{skipped} skipped case(s) counted as not passed"
        if total == 0:
            note = note or "no test cases discovered"
        return total, passed, failed, note

    def run(self) -> ScoreReport:
        weight = TOTAL_POINTS / len(MODULES)
        module_scores: List[ModuleScore] = []
        for key, display_name, test_file in MODULES:
            total, passed, failed, note = self.run_module_tests(test_file)
            pass_rate = (passed / total) if total else 0.0
            score = round(pass_rate * weight, 2)
            module_scores.append(
                ModuleScore(
                    module_key=key,
                    module_name=display_name,
                    test_file=test_file,
                    total_cases=total,
                    passed_cases=passed,
                    failed_cases=failed,
                    pass_rate=round(pass_rate, 4),
                    score=score,
                    note=note,
                )
            )
        total_score = round(sum(m.score for m in module_scores), 2)
        return ScoreReport(
            module_scores=module_scores,
            total_score=total_score,
            generated_at=_dt.datetime.now(),
            output_format=self.output_format,
            identity=self.identity,
            script_name=self.script_name,
        )


def main(argv: Optional[List[str]] = None) -> int:
    """Stand-alone entry point for the scoring script."""
    import argparse

    parser = argparse.ArgumentParser(description="Compute local quality scores.")
    parser.add_argument("--employee-id", default=None, help="Employee ID")
    parser.add_argument("--name", default=None, help="Participant name")
    parser.add_argument("--format", choices=OUTPUT_FORMATS, default="text")
    parser.add_argument("--output", default=None, help="Write report to this file")
    args = parser.parse_args(argv)

    identity = None
    if args.employee_id or args.name:
        identity = UserIdentity(args.employee_id or "", args.name or "")

    report = ScoringScript(identity=identity, output_format=args.format).run()
    text = report.render()
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"Report written to {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
