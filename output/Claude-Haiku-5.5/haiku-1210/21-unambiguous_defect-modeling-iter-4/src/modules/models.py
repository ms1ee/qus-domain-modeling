"""Domain models shared across the lottery system."""

from dataclasses import dataclass, field
from enum import Enum


WEIGHT_RULE_LABELS = {
    "equal": "统一加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

DISPLAY_COLORS = ("red", "blue", "green")


class WeightRuleType(str, Enum):
    """Weight calculation rules available for prizes."""

    UNIFORM = "equal"
    POINTS = "score"
    TENURE = "tenure"

    @property
    def label(self) -> str:
        return WEIGHT_RULE_LABELS[self.value]


@dataclass
class Employee:
    """An employee record imported from the employee list."""

    name: str
    employee_id: str
    participation_points: int
    length_of_employment_months: int

    @property
    def department_code(self) -> str:
        return self.employee_id[:2]

    def to_engine_dict(self) -> dict:
        return {
            "name": self.name,
            "employee_id": self.employee_id,
            "score": self.participation_points,
            "tenure": self.length_of_employment_months,
        }


@dataclass
class Prize:
    """A prize configured in a lottery rule."""

    name: str
    quantity: int
    weight_rule: WeightRuleType
    repeat_winners_allowed: bool
    draw_order: int = 0
    display_color: str = "default"

    def to_engine_dict(self) -> dict:
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule.value,
            "allow_duplicate": self.repeat_winners_allowed,
        }


@dataclass
class LotteryRule:
    """A set of prizes together with risk and confirmation status."""

    prizes: list = field(default_factory=list)
    repeated_winner_risk_detected: bool = False
    confirmed: bool = False

    @property
    def total_prizes(self) -> int:
        return len(self.prizes)
