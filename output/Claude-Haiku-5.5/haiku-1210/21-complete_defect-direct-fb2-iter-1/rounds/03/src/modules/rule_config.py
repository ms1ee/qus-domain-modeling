"""Lottery rule configuration: prizes, ordering, and summary."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the ordered list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a descriptive message on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Invalid weight rule.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Prize index out of range.")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if not 0 <= from_index < len(self._prizes):
            raise ValueError("Source prize index out of range.")
        if not 0 <= to_index < len(self._prizes):
            raise ValueError("Target prize index out of range.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self):
        """Return a copy of the prize list in draw order."""
        return [dict(prize) for prize in self._prizes]

    def is_empty(self):
        return not self._prizes

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def duplicate_risk_messages(self, total_employees):
        """Return warning messages about possible repeated winners or shortages."""
        messages = []
        duplicate_prizes = [p["name"] for p in self._prizes if p["allow_duplicate"]]
        if duplicate_prizes and len(self._prizes) > 1:
            messages.append(
                "WARNING: Repeated winners are possible. Prizes allowing repeats: "
                + ", ".join(duplicate_prizes)
            )
        if not duplicate_prizes and self.total_quantity() > total_employees:
            messages.append(
                "WARNING: Total prize quantity exceeds the number of employees; "
                "later prizes may not be fully drawn."
            )
        return messages

    def summary_text(self, total_employees):
        """Return the rule summary shown before the draw starts."""
        lines = ["", "=== Lottery Rule Summary ==="]
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        lines.append("Prize list (in draw order):")
        lines.append(
            f"  {'No.':<5}{'Prize':<20}{'Qty':>5}  {'Weight rule':<26}{'Repeat allowed'}"
        )
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {index:<5}{prize['name']:<20}{prize['quantity']:>5}  "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]:<26}{repeat}"
            )
        warnings = self.duplicate_risk_messages(total_employees)
        if warnings:
            lines.append("")
            lines.extend(warnings)
        lines.append("")
        return "\n".join(lines)
