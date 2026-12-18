"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_ORDER = ["equal", "score", "tenure"]

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Stores and validates the list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validation. Returns a copy of the stored prize dict."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"Maximum of {MAX_PRIZES} prizes allowed.")
        if any(p["name"].lower() == name.lower() for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at a 0-based index and return it."""
        if index < 0 or index >= len(self._prizes):
            raise IndexError("Prize index out of range.")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if from_index < 0 or from_index >= len(self._prizes):
            raise IndexError("Prize index out of range.")
        if to_index < 0 or to_index >= len(self._prizes):
            raise IndexError("Target position out of range.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def clear(self):
        """Remove all prizes."""
        self._prizes = []

    def get_prizes(self):
        """Return a copy of the prize list in draw order."""
        return [dict(p) for p in self._prizes]

    def total_prizes(self):
        return len(self._prizes)

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """True when at least one prize allows repeated winners."""
        return any(p["allow_duplicate"] for p in self._prizes)

    def build_summary(self, employee_count=None):
        """Return a human-readable rule summary."""
        lines = []
        lines.append("=" * 60)
        lines.append("Lottery Rule Summary")
        lines.append("=" * 60)
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULES[prize['weight_rule']]} | Repeat allowed: {repeat}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        if employee_count is not None and self.total_quantity() > employee_count:
            lines.append(
                "Note: total items exceed the number of employees; "
                "later no-repeat prizes may not be fully drawn."
            )
        if self.has_repeat_risk():
            lines.append(
                "RISK: Repeated winners are possible (some prizes allow repeats)."
            )
        else:
            lines.append("No repeated-winner risk: each person can win at most one prize.")
        return "\n".join(lines)
