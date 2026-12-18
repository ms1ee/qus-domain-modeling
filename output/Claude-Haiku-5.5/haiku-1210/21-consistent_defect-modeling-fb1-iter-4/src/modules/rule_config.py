"""Lottery rule configuration: prizes, weighting rules and repeat-win risk."""

from __future__ import annotations

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": ("equal", "Uniform weighting: every employee has an equal chance."),
    "2": (
        "score",
        "Points-based weighting: probability is inversely proportional to participation points.",
    ),
    "3": (
        "tenure",
        "Tenure-based weighting: probability is proportional to length of employment "
        "(weight = individual value / total value).",
    ),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfigurator:
    """Holds the ordered list of prizes for a lottery.

    Each prize is a dict with keys:
        name, quantity, weight_rule ('equal' | 'score' | 'tenure'), allow_duplicate (bool)
    """

    def __init__(self) -> None:
        self._prizes: list[dict] = []

    @property
    def prizes(self) -> list[dict]:
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists. Names must be unique.")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )

    def remove_prize(self, index: int) -> None:
        self._check_index(index)
        del self._prizes[index]

    def move_prize(self, from_index: int, to_index: int) -> None:
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def clear(self) -> None:
        self._prizes.clear()

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when several prizes exist and some allow repeat wins."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def build_summary(self) -> str:
        lines = ["", "=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
        for idx, prize in enumerate(self._prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)} (maximum {MAX_PRIZES})")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners. Some prizes allow repeat wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("Repeated-winner risk: none detected.")
        return "\n".join(lines)

    def _check_index(self, index: int) -> None:
        if index < 0 or index >= len(self._prizes):
            raise RuleConfigError("Prize position is out of range.")
