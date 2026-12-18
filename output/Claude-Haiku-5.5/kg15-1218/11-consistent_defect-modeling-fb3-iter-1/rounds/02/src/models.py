"""Data models used by the platform (users, submissions, scores)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class User:
    """A user identified by employee ID and name."""

    employee_id: str
    name: str


@dataclass
class Submission:
    """A scoring submission made by a user."""

    submission_id: str
    submitted_at: datetime
    user: User


@dataclass
class TestCaseResult:
    """Outcome of a single test case."""

    name: str
    category: str
    expected_result: str
    passed: bool


@dataclass
class ModuleScore:
    """Pass rate and score for one functional module."""

    module_name: str
    total_tests: int = 0
    passed_tests: int = 0
    pass_rate: float = 0.0
    score: float = 0.0


@dataclass
class ScoreReport:
    """Aggregated score report for a submission."""

    generated_at: datetime
    total_score: float
    output_format: str = "json"
    submission: Submission | None = None
    module_scores: list[ModuleScore] = field(default_factory=list)
