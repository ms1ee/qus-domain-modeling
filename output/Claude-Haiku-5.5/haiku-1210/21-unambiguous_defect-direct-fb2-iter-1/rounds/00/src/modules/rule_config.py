"""Lottery prize rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Stores and validates the prize configuration of one lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self) -> list:
        return [dict(p) for p in self._prizes]

    def is_full(self) -> bool:
        return len(self._prizes) >= MAX_PRIZES

    def is_empty(self) -> bool:
        return not self._prizes

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        """Add a prize. Raises ValueError on invalid configuration."""
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be True or False.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        del self._prizes[index]

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one position to another (0-based)."""
        count = len(self._prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("Invalid prize position.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def total_quantity(self) -> int:
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self) -> bool:
        """True if winners of an earlier prize may win a later prize."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def get_warnings(self, employee_count: int) -> list:
        warnings = []
        if self.total_quantity() > employee_count:
            warnings.append(
                f"Warning: total prize items ({self.total_quantity()}) exceed "
                f"the number of employees ({employee_count}); some draws may be terminated."
            )
        for p in self._prizes:
            if p["quantity"] > employee_count:
                warnings.append(
                    f"Warning: prize '{p['name']}' ({p['quantity']} items) exceeds "
                    f"the number of employees ({employee_count})."
                )
        return warnings

    def summary_text(self, employee_count: int) -> str:
        lines = ["=== Prize Rule Summary ==="]
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        for index, p in enumerate(self._prizes, 1):
            repeat = "Yes" if p["allow_duplicate"] else "No"
            lines.append(
                f"  {index}. {p['name']} | Items: {p['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"Repeat wins allowed: {repeat}"
            )
        lines.append(f"Total prize items: {self.total_quantity()}")
        for warning in self.get_warnings(employee_count):
            lines.append(warning)
        return "\n".join(lines)

    def to_engine_prizes(self) -> list:
        return [dict(p) for p in self._prizes]
