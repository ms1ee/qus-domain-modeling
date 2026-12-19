"""Domain models for the data processing and automated testing platform."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime

PLATFORM_NAME = "Localized Data Processing and Automated Testing Platform"
PLATFORM_VERSION = "1.0.0"
PLATFORM_DESCRIPTION = (
    "Local data processing utilities verified by automated unit tests, "
    "with command-line execution and local score feedback."
)


@dataclass
class UserIdentity:
    """Identity of the person submitting a run."""

    employee_id: str = ""
    name: str = ""

    def to_dict(self) -> dict:
        return {"employeeId": self.employee_id, "name": self.name}


@dataclass
class DataProcessingModule:
    """A functional module of the platform."""

    name: str
    description: str
    functions: list = field(default_factory=list)


@dataclass
class Platform:
    """Top-level platform description."""

    name: str
    version: str
    description: str
    modules: list = field(default_factory=list)

    @classmethod
    def default(cls) -> "Platform":
        utils_module = DataProcessingModule(
            name="utils",
            description="Core data processing functions.",
            functions=[
                "compare_numbers",
                "filter_data",
                "create_adder",
                "extract_unique",
                "recursive_replace",
                "batch_map_replace",
            ],
        )
        return cls(PLATFORM_NAME, PLATFORM_VERSION, PLATFORM_DESCRIPTION, [utils_module])


@dataclass
class ModuleScore:
    """Score of a single module."""

    module_name: str
    passed: int
    total: int
    pass_rate: float
    score: float

    def to_dict(self) -> dict:
        return {
            "moduleName": self.module_name,
            "passed": self.passed,
            "total": self.total,
            "passRate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class ScoreReport:
    """Aggregated score report of an evaluation."""

    total_score: float
    overall_pass_rate: float
    generated_at: datetime
    module_scores: list = field(default_factory=list)
    identity: UserIdentity = field(default_factory=UserIdentity)

    def to_dict(self) -> dict:
        return {
            "totalScore": self.total_score,
            "overallPassRate": self.overall_pass_rate,
            "generatedAt": self.generated_at.isoformat(),
            "identity": self.identity.to_dict(),
            "moduleScores": [s.to_dict() for s in self.module_scores],
        }


@dataclass
class ExecutionRun:
    """A single command-line execution."""

    command: str
    identity: UserIdentity
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    timestamp: datetime = field(default_factory=datetime.now)
    status: str = "started"

    def finish(self, status: str) -> "ExecutionRun":
        self.status = status
        return self

    def to_dict(self) -> dict:
        return {
            "runId": self.run_id,
            "command": self.command,
            "timestamp": self.timestamp.isoformat(),
            "status": self.status,
            "identity": self.identity.to_dict(),
        }
