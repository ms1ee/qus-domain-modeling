"""Data models for the platform (derived from the domain model)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass(frozen=True)
class Platform:
    """The platform itself."""

    name: str
    version: str
    runtime_language: str


PLATFORM = Platform(
    name="Local Data Processing and Automated Testing Platform",
    version="1.0.0",
    runtime_language="Python 3.10",
)


@dataclass(frozen=True)
class Submitter:
    """Identity of the person submitting/running the platform."""

    employee_id: str
    name: str


@dataclass(frozen=True)
class ProcessingModule:
    """A functional module verified by a group of tests."""

    name: str
    description: str
    test_pattern: str


@dataclass
class ModuleScore:
    """Pass statistics and score for one processing module."""

    module_name: str
    total_tests: int
    passed_tests: int
    pass_rate: float
    score: float
    failures: List[str] = field(default_factory=list)


@dataclass
class ScoreReport:
    """Aggregated score report across all modules."""

    total_score: float
    generated_at: datetime
    module_scores: List[ModuleScore] = field(default_factory=list)
    submitter: Optional[Submitter] = None


@dataclass
class ExecutionRun:
    """One execution of a command-line command."""

    started_at: datetime
    ended_at: datetime
    status: str
    report: Optional[ScoreReport] = None
    submitter: Optional[Submitter] = None
