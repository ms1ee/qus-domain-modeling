"""Domain model classes for the data processing platform."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List


@dataclass(frozen=True)
class Platform:
    name: str
    version: str
    description: str


PLATFORM = Platform(
    name="Local Data Processing and Automated Testing Platform",
    version="1.0.0",
    description=(
        "Command-line platform for common data processing operations "
        "with automated unit tests and local score feedback."
    ),
)


@dataclass
class DataProcessingModule:
    module_id: str
    name: str
    description: str


@dataclass
class ProcessingFunction:
    name: str
    function_type: str
    description: str


@dataclass
class TestResult:
    passed: bool
    executed_at: datetime
    error_message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "executed_at": self.executed_at.isoformat(),
            "error_message": self.error_message,
        }


@dataclass
class ModuleScore:
    module_name: str
    pass_rate: float
    score: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module_name": self.module_name,
            "pass_rate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class Submitter:
    employee_id: str
    name: str


@dataclass
class Submission:
    submission_id: str
    submitted_at: datetime


@dataclass
class ScoreReport:
    total_score: float
    generated_at: datetime
    module_scores: List[ModuleScore] = field(default_factory=list)
    submission_id: str = ""
    employee_id: str = ""
    name: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "submission_id": self.submission_id,
            "employee_id": self.employee_id,
            "name": self.name,
            "generated_at": self.generated_at.isoformat(),
            "total_score": self.total_score,
            "module_scores": [m.to_dict() for m in self.module_scores],
        }


@dataclass
class CommandExecution:
    command: str
    parameters: str
    executed_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command": self.command,
            "parameters": self.parameters,
            "executed_at": self.executed_at.isoformat(),
        }
