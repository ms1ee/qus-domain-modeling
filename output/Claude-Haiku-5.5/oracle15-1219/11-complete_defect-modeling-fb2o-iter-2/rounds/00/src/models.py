"""Domain model classes for users, submissions, and scoring reports."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class User:
    employee_id: str
    name: str

    def to_dict(self):
        return {"employeeId": self.employee_id, "name": self.name}


@dataclass
class Submission:
    submission_id: str
    timestamp: datetime
    status: str
    user: User
    interface: str = "command-line"

    def to_dict(self):
        return {
            "submissionId": self.submission_id,
            "timestamp": self.timestamp.isoformat(),
            "status": self.status,
            "user": self.user.to_dict(),
            "interface": self.interface,
        }


@dataclass
class ModuleScore:
    module_name: str
    pass_rate: float
    score: float

    def to_dict(self):
        return {
            "moduleName": self.module_name,
            "passRate": self.pass_rate,
            "score": self.score,
        }


@dataclass
class ScoringReport:
    generated_at: datetime
    total_score: float
    output_format: str
    module_scores: List[ModuleScore] = field(default_factory=list)
    failures: List[dict] = field(default_factory=list)
    submission: Optional[Submission] = None
    passed: int = 0
    failed: int = 0
    skipped: int = 0

    def to_dict(self):
        return {
            "generatedAt": self.generated_at.isoformat(),
            "totalScore": self.total_score,
            "outputFormat": self.output_format,
            "moduleScores": [s.to_dict() for s in self.module_scores],
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "failures": list(self.failures),
            "submission": self.submission.to_dict() if self.submission else None,
        }
