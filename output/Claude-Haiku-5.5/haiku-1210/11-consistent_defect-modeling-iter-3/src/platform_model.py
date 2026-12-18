"""Domain model classes for the data processing and testing platform."""
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import List


@dataclass
class Platform:
    name: str = "Localized Data Processing and Testing Platform"
    version: str = "1.0.0"
    environment: str = field(default_factory=lambda: sys.platform)


@dataclass
class Module:
    name: str
    description: str = ""


@dataclass
class ProcessingFunction:
    name: str
    description: str
    input_parameters: str
    return_type: str


@dataclass
class TestCase:
    test_id: str
    scenario_type: str  # normal / abnormal / boundary
    description: str
    expected_result: str
    passed: bool = False


@dataclass
class ModuleScore:
    module_name: str
    total_tests: int = 0
    passed_tests: int = 0

    @property
    def pass_rate(self) -> float:
        if self.total_tests == 0:
            return 0.0
        return self.passed_tests / self.total_tests

    @property
    def score(self) -> float:
        return round(self.pass_rate * 100.0, 2)

    def to_dict(self) -> dict:
        return {
            "moduleName": self.module_name,
            "totalTests": self.total_tests,
            "passedTests": self.passed_tests,
            "passRate": round(self.pass_rate, 4),
            "score": self.score,
        }


@dataclass
class ScoreReport:
    report_id: str
    generated_at: datetime
    module_scores: List[ModuleScore] = field(default_factory=list)
    output_path: str = ""

    @property
    def total_score(self) -> float:
        if not self.module_scores:
            return 0.0
        total = sum(ms.score for ms in self.module_scores) / len(self.module_scores)
        return round(total, 2)

    def to_dict(self) -> dict:
        return {
            "reportId": self.report_id,
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "totalScore": self.total_score,
            "outputPath": self.output_path,
            "moduleScores": [ms.to_dict() for ms in self.module_scores],
        }


@dataclass
class Submitter:
    employee_id: str = "anonymous"
    name: str = "anonymous"
