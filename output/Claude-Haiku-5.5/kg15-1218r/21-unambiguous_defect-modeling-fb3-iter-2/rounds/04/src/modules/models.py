"""Domain data classes shared across modules."""

from dataclasses import dataclass


@dataclass
class Employee:
    """A single employee record imported from the employee list."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department_code(self):
        """Department code parsed from the first two digits of the employee ID."""
        return self.employee_id[:2]

    def to_engine_dict(self):
        """Convert to the dict format expected by LotteryEngine."""
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }


@dataclass
class StatisticalTest:
    """Outcome of a statistical test used in the fairness report."""

    test_name: str
    statistic: float
    p_value: float
    significant: bool
