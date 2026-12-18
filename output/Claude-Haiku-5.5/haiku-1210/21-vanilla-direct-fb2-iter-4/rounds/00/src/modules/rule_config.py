"""Lottery rule configuration: prizes, weighting rules and repeat-winner checks."""


WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

MAX_PRIZES = 5


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self) -> list:
        """Ordered copy of the configured prizes."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        name = str(name).strip()
        if not name:
            raise RuleConfigError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("Invalid weight calculation rule.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize index.")
        del self._prizes[index]

    def reorder(self, order: list) -> None:
        """Reorder prizes. `order` is a permutation of zero-based indices."""
        if sorted(order) != list(range(len(self._prizes))):
            raise RuleConfigError("The new order must contain every prize exactly once.")
        self._prizes = [self._prizes[i] for i in order]

    def clear(self) -> None:
        self._prizes = []

    def total_quantity(self) -> int:
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self) -> bool:
        """True if any prize allows repeated wins, so the same person may win more than once."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def summary_lines(self, employee_count: int) -> list:
        lines = ["Lottery rule summary:"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of winners: {self.total_quantity()}")
        if self.total_quantity() > employee_count:
            lines.append("Warning: total number of winners exceeds the number of employees.")
        if self.has_repeat_risk():
            lines.append(
                "Warning: RISK OF REPEATED WINNERS - some prizes allow repeated wins."
            )
        else:
            lines.append("No risk of repeated winners.")
        return lines
