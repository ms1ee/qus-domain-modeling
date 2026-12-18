"""Domain data classes."""

from dataclasses import dataclass


@dataclass
class Employee:
    """A single employee record from the imported list."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment: int

    @property
    def department(self) -> str:
        """Department code parsed from the first two characters of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self) -> dict:
        """Convert to the dictionary format expected by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment,
        }
