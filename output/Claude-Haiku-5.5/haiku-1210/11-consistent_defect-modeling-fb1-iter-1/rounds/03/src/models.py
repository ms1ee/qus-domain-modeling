"""Domain model classes used by the platform."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

_QUANT_RATE = Decimal("0.0001")
_QUANT_SCORE = Decimal("0.01")


@dataclass
class UserIdentity:
    """Identity of the person submitting a run (employee ID and name)."""

    employee_id: str = "anonymous"
    name: str = "anonymous"


@dataclass
class Submission:
    """A recorded run of the platform by a user."""

    submitted_by: UserIdentity = field(default_factory=UserIdentity)
    submission_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    submitted_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "submissionId": self.submission_id,
            "submittedAt": self.submitted_at.isoformat(),
            "employeeId": self.submitted_by.employee_id,
            "name": self.submitted_by.name,
        }


@dataclass
class ModulePassRate:
    """Pass statistics for one functional module (one test module)."""

    module_name: str
    passed_count: int
    total_count: int

    @property
    def pass_rate(self) -> Decimal:
        """Fraction of passed tests, between 0 and 1 (4 decimal places)."""
        if self.total_count == 0:
            return Decimal("0").quantize(_QUANT_RATE)
        ratio = Decimal(self.passed_count) / Decimal(self.total_count)
        return ratio.quantize(_QUANT_RATE, rounding=ROUND_HALF_UP)

    def to_dict(self):
        return {
            "module": self.module_name,
            "passedCount": self.passed_count,
            "totalCount": self.total_count,
            "passRate": str(self.pass_rate),
        }


@dataclass
class ScoreReport:
    """Score report aggregating module pass rates."""

    platform_name: str
    platform_version: str
    submission: Submission
    module_rates: list = field(default_factory=list)
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def total_score(self) -> Decimal:
        """Average module pass rate expressed on a 0-100 scale (2 decimal places)."""
        if not self.module_rates:
            return Decimal("0").quantize(_QUANT_SCORE)
        average = sum(rate.pass_rate for rate in self.module_rates) / len(self.module_rates)
        return (average * 100).quantize(_QUANT_SCORE, rounding=ROUND_HALF_UP)

    def to_dict(self):
        return {
            "platform": {"name": self.platform_name, "version": self.platform_version},
            "submission": self.submission.to_dict(),
            "modules": [rate.to_dict() for rate in self.module_rates],
            "totalScore": str(self.total_score),
            "generatedAt": self.generated_at.isoformat(),
        }
