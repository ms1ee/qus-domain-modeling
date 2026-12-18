"""Lottery rule configuration: prizes, weighting rules and summaries."""


class RuleConfig:
    """Holds and validates the ordered list of prizes."""

    MAX_PRIZES = 5
    VALID_RULES = ("equal", "score", "tenure")
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field. Returns the new prize."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.VALID_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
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

    def remove_prize(self, index):
        """Remove the prize at the zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("Invalid prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible if a prize allows repeats and there are multiple prizes."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self):
        """Return the rule summary as text."""
        lines = [
            "=== Lottery Rule Summary ===",
            f"Total prizes: {len(self._prizes)} / {self.MAX_PRIZES}",
        ]
        if not self._prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weight: {self.RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins: {repeat}"
            )
        lines.append("Weight formula: individual weight = individual metric / total metric")
        return "\n".join(lines)
