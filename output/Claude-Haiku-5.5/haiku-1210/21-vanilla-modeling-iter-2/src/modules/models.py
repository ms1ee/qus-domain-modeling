"""Shared data models for the lottery system."""

from dataclasses import dataclass

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


@dataclass
class Employee:
    """A single employee record."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment: int

    @property
    def department(self) -> str:
        """Department code: the first two digits of the employee ID."""
        return self.employee_id[:2]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment,
        }


@dataclass
class Prize:
    """A prize configured for the lottery."""

    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool
    draw_order: int = 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }
