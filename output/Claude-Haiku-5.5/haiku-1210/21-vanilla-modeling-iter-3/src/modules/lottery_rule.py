"""Lottery rule configuration: prizes, validation, risk check and summary."""

from typing import Any, Dict, List

MAX_PRIZES = 5

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryRule:
    """Holds the ordered list of prizes and the confirmation state."""

    def __init__(self) -> None:
        self._prizes: List[Dict[str, Any]] = []
        self.confirmed: bool = False

    @property
    def prizes(self) -> List[Dict[str, Any]]:
        """Prizes in draw order (copies)."""
        return [dict(p) for p in self._prizes]

    @property
    def total_prizes(self) -> int:
        return len(self._prizes)

    def validate_prize_name(self, name: str) -> str:
        """Validate a prize name (non-empty and unique); return the stripped name."""
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == cleaned for p in self._prizes):
            raise ValueError(f"Prize name '{cleaned}' already exists.")
        return cleaned

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize after validating all its settings."""
        if self.total_prizes >= MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes can be configured.")
        cleaned = self.validate_prize_name(name)
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeated-win setting must be a boolean.")
        self._prizes.append(
            {
                "name": cleaned,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def remove_prize(self, index: int) -> None:
        """Remove the prize at a 0-based index."""
        self._check_index(index)
        del self._prizes[index]

    def move_prize(self, index: int, up: bool) -> None:
        """Move the prize at a 0-based index one position up or down in draw order."""
        self._check_index(index)
        target = index - 1 if up else index + 1
        if target < 0 or target >= len(self._prizes):
            raise ValueError("Cannot move the prize further in that direction.")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]

    def _check_index(self, index: int) -> None:
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize number.")

    def has_repeat_risk(self) -> bool:
        """True if any prize allows repeated wins, so the same person may win several prizes."""
        return any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self) -> List[str]:
        """Human-readable rule summary including the repeated-winner risk reminder."""
        lines = ["=== Lottery Rule Summary ===", f"Total prizes: {self.total_prizes}"]
        for position, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {position}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULES[prize['weight_rule']]} | "
                f"Repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners - some prizes allow repeated wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners: each employee can win at most one prize.")
        return lines

    def confirm(self) -> None:
        """Mark the rule as confirmed; at least one prize is required."""
        if not self._prizes:
            raise ValueError("At least one prize must be configured.")
        self.confirmed = True
