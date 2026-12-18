"""Lottery prize rule configuration."""


class LotteryRules:
    """Stores prize configurations for the draw."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes: list[dict] = []

    @property
    def prizes(self) -> list[dict]:
        """Return a copy of the prize list in draw order."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str,
                  allow_duplicate: bool) -> dict:
        """Add a prize. Raises ValueError if the configuration is invalid."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name already exists: {name}")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize to a new position (0-based indexes)."""
        if not (0 <= from_index < len(self._prizes)) or not (0 <= to_index < len(self._prizes)):
            raise ValueError("Prize index out of range.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def clear(self) -> None:
        self._prizes = []

    def has_repeat_risk(self) -> bool:
        """True if a later prize allows previous winners to win again."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def summary_lines(self) -> list[str]:
        """Human-readable rule summary."""
        lines = ["Prize list (draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        return lines
