"""Domain model dataclasses for the platform."""

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class Platform:
    name: str
    version: str
    description: str


@dataclass
class Module:
    module_id: str
    name: str
    description: str


@dataclass
class User:
    employee_id: str
    name: str

    def to_dict(self):
        return asdict(self)


@dataclass
class TestRun:
    run_id: str
    timestamp: datetime
    command: str
    status: str = "PENDING"

    def to_dict(self):
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp.isoformat(timespec="seconds"),
            "command": self.command,
            "status": self.status,
        }


@dataclass
class ModuleScore:
    module_id: str
    name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float

    def to_dict(self):
        return asdict(self)


@dataclass
class ScoringReport:
    report_id: str
    generated_at: datetime
    total_score: float
    output_format: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    user: Optional[User] = None
    run: Optional[TestRun] = None

    def to_dict(self):
        return {
            "report_id": self.report_id,
            "generated_at": self.generated_at.isoformat(timespec="seconds"),
            "total_score": self.total_score,
            "max_score": 100.0,
            "output_format": self.output_format,
            "user": self.user.to_dict() if self.user else None,
            "run": self.run.to_dict() if self.run else None,
            "module_scores": [score.to_dict() for score in self.module_scores],
        }


@dataclass
class Documentation:
    file_name: str
    sections: List[str] = field(default_factory=list)


PLATFORM = Platform(
    name="Localized Data Processing and Automated Testing Platform",
    version="1.0.0",
    description="Local data processing operations verified by automated unit tests and scoring.",
)
