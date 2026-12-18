"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_EXPLANATION = (
    "Uniform weighting: every employee has an equal chance.\n"
    "Points-based weighting: probability proportional to participation points "
    "(individual weight = individual points / total points).\n"
    "Tenure-based weighting: probability proportional to length of employment "
    "(individual weight = individual tenure / total tenure)."
)


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name: str, quantity: int, weight_rule: str,
                  allow_duplicate: bool) -> dict:
        if not isinstance(name, str) or not name.strip():
            raise RuleConfigError("Prize name cannot be empty.")
        name = name.strip()
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists; it must be unique.")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Quantity must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_OPTIONS:
            raise RuleConfigError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        """Remove a prize by 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize index.")
        return self._prizes.pop(index)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one 0-based position to another (changes draw order)."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise RuleConfigError("Invalid prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self) -> list:
        return [dict(prize) for prize in self._prizes]

    def is_empty(self) -> bool:
        return not self._prizes

    def count(self) -> int:
        return len(self._prizes)

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when more than one prize exists and any prize allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def build_summary(self) -> str:
        lines = ["=== Lottery Rule Summary ===",
                 f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_OPTIONS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        if self.has_repeat_risk():
            lines.append("WARNING: Repeated winners are possible under the current configuration "
                         "(a prize allows repeat wins across multiple prizes).")
        return "\n".join(lines)
