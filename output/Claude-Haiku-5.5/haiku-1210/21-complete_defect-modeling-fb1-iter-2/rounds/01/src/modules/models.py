"""Domain data classes for employees and prizes."""

from dataclasses import dataclass

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


@dataclass
class Employee:
    name: str
    employee_id: str
    participation_points: int
    length_of_employment: int

    @property
    def department(self) -> str:
        """Department code: the first 2 digits of the employee ID."""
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
    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }
