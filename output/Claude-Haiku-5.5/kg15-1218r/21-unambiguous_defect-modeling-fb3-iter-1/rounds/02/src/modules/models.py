"""Shared data models and constants for the lottery system."""
from __future__ import annotations

from dataclasses import dataclass

WEIGHT_EQUAL = "equal"
WEIGHT_SCORE = "score"
WEIGHT_TENURE = "tenure"
WEIGHT_RULES = (WEIGHT_EQUAL, WEIGHT_SCORE, WEIGHT_TENURE)
WEIGHT_RULE_LABELS = {
    WEIGHT_EQUAL: "Uniform weighting",
    WEIGHT_SCORE: "Points-based weighting",
    WEIGHT_TENURE: "Tenure-based weighting",
}
MAX_PRIZES = 5


@dataclass
class Employee:
    """A single employee record imported from the employee list."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department(self) -> str:
        """Department code parsed from the first two digits of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self) -> dict:
        """Convert to the dictionary format expected by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }


@dataclass
class Prize:
    """A prize configured in the lottery rules."""

    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool

    @property
    def weight_label(self) -> str:
        return WEIGHT_RULE_LABELS[self.weight_rule]

    def to_engine_dict(self) -> dict:
        """Convert to the dictionary format expected by LotteryEngine."""
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }
