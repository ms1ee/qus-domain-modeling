"""Lottery rule configuration: prizes, weight rules and repeat-winner checks."""
from __future__ import annotations

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prize configurations."""

    def __init__(self) -> None:
        self._prizes: list[dict] = []

    # ---------------------------------------------------------------- editing
    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        clean_name = str(name).strip()
        if not clean_name:
            raise RuleConfigError("Prize name must not be empty.")
        for prize in self._prizes:
            if prize["name"].casefold() == clean_name.casefold():
                raise RuleConfigError(f"Prize name must be unique: '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("Repeated-win option must be a boolean.")
        prize = {
            "name": clean_name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize position.")
        return self._prizes.pop(index)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one position to another (0-based)."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise RuleConfigError("Invalid prize position.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    # ---------------------------------------------------------------- queries
    def get_prizes(self) -> list[dict]:
        return [dict(prize) for prize in self._prizes]

    def is_full(self) -> bool:
        return len(self._prizes) >= MAX_PRIZES

    def total_quantity(self) -> int:
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when a prize allowing repeats is followed by another prize."""
        return any(prize["allow_duplicate"] for prize in self._prizes[:-1])

    def summary_lines(self, employee_count: int | None = None) -> list[str]:
        lines = ["=== Rule Summary ===", "Prize list (in draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeated wins allowed: {repeat}"
            )
        lines.append(f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})")
        lines.append(f"Total winner slots: {self.total_quantity()}")
        if employee_count is not None and self.total_quantity() > employee_count:
            lines.append("Warning: total winner slots exceed the number of employees; some draws may be terminated.")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. A prize that allows repeated wins is drawn "
                "before other prizes, so its winners may win again later."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return lines
