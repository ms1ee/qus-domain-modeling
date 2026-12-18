"""Lottery rule (prize) configuration."""

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the configured prizes and validates them."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field. Returns a copy of the prize."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("Invalid prize index.")
        return self.prizes.pop(index)

    def move_prize(self, index, new_index):
        """Move a prize from zero-based index to new_index (adjusts draw order)."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("Invalid prize index.")
        if new_index < 0 or new_index >= len(self.prizes):
            raise ValueError("Invalid target position.")
        prize = self.prizes.pop(index)
        self.prizes.insert(new_index, prize)

    def get_prizes(self):
        """Return copies of the configured prizes in draw order."""
        return [dict(prize) for prize in self.prizes]

    def has_repeat_risk(self):
        """True if a prize allows repeats and later prizes could repeat its winners."""
        last = len(self.prizes) - 1
        return any(
            prize["allow_duplicate"] for index, prize in enumerate(self.prizes) if index < last
        )

    def summary(self):
        """Return a text summary of the rule configuration."""
        lines = ["Lottery rule summary:"]
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat winners allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Winners of a prize that allows "
                "repeats may also win later prizes."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
