"""Employee data model."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Employee:
    """A single employee record imported from the employee list."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department_code(self) -> str:
        """Department code parsed from the first two digits of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self) -> dict:
        """Convert the employee into the dictionary format used by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }
