"""Domain data classes derived from the PRD domain model."""
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class User:
    """Identity of the person submitting an execution."""
    employeeId: str
    name: str


@dataclass
class Execution:
    """A single command-line execution of the platform."""
    executionId: str
    timestamp: datetime
    commandLine: str
    user: Optional[User] = None

    @classmethod
    def create(cls, command_line: str, user: Optional[User] = None) -> "Execution":
        return cls(
            executionId=uuid.uuid4().hex,
            timestamp=datetime.now(),
            commandLine=command_line,
            user=user,
        )


@dataclass
class FunctionalModule:
    """A functional module of the platform."""
    moduleName: str
    description: str


@dataclass
class TestResult:
    """Outcome of a single unit test."""
    testName: str
    moduleName: str
    passed: bool
    errorMessage: str = ""
    durationMs: float = 0.0


@dataclass
class ModuleScore:
    """Score of a single functional module."""
    moduleName: str
    totalTests: int
    passedTests: int
    passRate: float
    score: float


@dataclass
class ScoreReport:
    """Aggregated score report for an execution."""
    overallPassRate: float
    totalScore: float
    generatedAt: datetime
    moduleScores: List[ModuleScore] = field(default_factory=list)
    execution: Optional[Execution] = None
