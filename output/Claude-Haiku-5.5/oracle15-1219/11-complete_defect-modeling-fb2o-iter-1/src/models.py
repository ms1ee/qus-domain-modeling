"""Domain model of the platform (dataclasses shared by all components)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
TOTAL_SCORE = 100.0


@dataclass
class Platform:
    """The platform itself."""

    name: str = PLATFORM_NAME
    version: str = PLATFORM_VERSION


@dataclass
class DataProcessingModule:
    """A data processing module grouping related functions."""

    name: str
    description: str


@dataclass
class ProcessingFunction:
    """A single processing function provided by a module."""

    name: str
    description: str
    category: str


@dataclass
class TestResult:
    """Outcome of one executed unit test."""

    test_id: str
    name: str
    status: str  # passed | failed | error | skipped
    duration_ms: int
    error_message: str = ""


@dataclass
class ModuleScore:
    """Score of one processing function."""

    function_name: str
    pass_rate: float
    score: float
    max_score: float
    tests_total: int = 0
    tests_passed: int = 0


@dataclass
class UserIdentity:
    """Identity of the person submitting/running the platform."""

    employee_id: str
    name: str


@dataclass
class ExecutionRun:
    """One execution of the command-line interface."""

    run_id: str
    start_time: datetime
    end_time: datetime
    command_line_args: str


@dataclass
class ScoreReport:
    """Aggregated score report of an execution run."""

    total_score: float
    generated_at: datetime
    output_format: str
    module_scores: list[ModuleScore] = field(default_factory=list)
    user: Optional[UserIdentity] = None
    run_id: Optional[str] = None

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dictionary representation."""
        return {
            "platform": PLATFORM_NAME,
            "version": PLATFORM_VERSION,
            "runId": self.run_id,
            "user": (
                {"employeeId": self.user.employee_id, "name": self.user.name}
                if self.user
                else None
            ),
            "generatedAt": self.generated_at.isoformat(timespec="seconds"),
            "outputFormat": self.output_format,
            "totalScore": round(self.total_score, 2),
            "maxScore": TOTAL_SCORE,
            "modules": [
                {
                    "function": m.function_name,
                    "testsTotal": m.tests_total,
                    "testsPassed": m.tests_passed,
                    "passRate": round(m.pass_rate, 4),
                    "score": round(m.score, 2),
                    "maxScore": round(m.max_score, 2),
                }
                for m in self.module_scores
            ],
        }
