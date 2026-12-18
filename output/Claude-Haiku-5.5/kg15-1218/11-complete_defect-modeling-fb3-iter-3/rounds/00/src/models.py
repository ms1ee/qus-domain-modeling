"""Lightweight data models used by the platform."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import List, Optional


@dataclass
class Platform:
    name: str
    version: str


@dataclass
class User:
    employeeId: str
    name: str


@dataclass
class Submission:
    submissionId: str
    submittedAt: datetime
    user: Optional[User] = None


@dataclass
class ModuleScore:
    moduleName: str
    totalTests: int
    passedTests: int
    passRate: Decimal
    score: Decimal

    def to_dict(self):
        return {
            "moduleName": self.moduleName,
            "totalTests": self.totalTests,
            "passedTests": self.passedTests,
            "passRate": str(self.passRate),
            "score": str(self.score),
        }


@dataclass
class ScoreReport:
    reportId: str
    totalScore: Decimal
    generatedAt: datetime
    moduleScores: List[ModuleScore] = field(default_factory=list)
    submissionId: Optional[str] = None
    user: Optional[User] = None

    def to_dict(self):
        return {
            "reportId": self.reportId,
            "submissionId": self.submissionId,
            "employeeId": self.user.employeeId if self.user else None,
            "name": self.user.name if self.user else None,
            "totalScore": str(self.totalScore),
            "generatedAt": self.generatedAt.isoformat(timespec="seconds"),
            "moduleScores": [m.to_dict() for m in self.moduleScores],
        }
