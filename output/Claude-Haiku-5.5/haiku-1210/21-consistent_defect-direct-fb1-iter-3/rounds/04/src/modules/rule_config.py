"""Lottery rule (prize) configuration."""


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the ordered list of prizes."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self) -> list:
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> None:
        name = str(name).strip()
        if not name:
            raise RuleConfigError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists; names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("Repeated-win option must be a boolean.")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def remove_prize(self, index: int) -> None:
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize number.")
        del self._prizes[index]

    def reorder(self, order: list) -> None:
        """Reorder prizes; `order` is a list of current zero-based indices."""
        if sorted(order) != list(range(len(self._prizes))):
            raise RuleConfigError("Order must contain every prize index exactly once.")
        self._prizes = [self._prizes[i] for i in order]

    def clear(self) -> None:
        self._prizes = []

    def has_duplicate_risk(self) -> bool:
        """A repeat is possible when a prize after the first one allows repeated wins,
        because earlier winners are then eligible again."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def format_summary(self) -> str:
        lines = ["----- Lottery Rule Summary -----"]
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']}: quantity={prize['quantity']}, "
                f"weight={WEIGHT_RULE_LABELS[prize['weight_rule']]}, "
                f"repeat allowed={'yes' if prize['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_duplicate_risk():
            lines.append(
                "Risk: some prizes allow repeated wins, so the same employee may win more than one prize."
            )
        else:
            lines.append("Risk of repeated winners: none.")
        return "\n".join(lines)
