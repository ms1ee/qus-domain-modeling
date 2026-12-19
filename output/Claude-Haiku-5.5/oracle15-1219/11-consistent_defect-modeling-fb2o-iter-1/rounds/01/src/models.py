"""Data models used across the platform."""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional


@dataclass
class UserIdentity:
    employeeId: str
    name: str


@dataclass
class ExecutionRun:
    runId: str
    startedAt: datetime
    finishedAt: Optional[datetime]
    status: str


@dataclass
class UnitTestResult:
    testName: str
    scenarioType: str
    passed: bool


@dataclass
class ModuleScore:
    moduleName: str
    passRate: float
    score: float


@dataclass
class ScoreReport:
    totalScore: float
    generatedAt: datetime
    outputPath: str
    moduleScores: Optional[List[ModuleScore]] = None
