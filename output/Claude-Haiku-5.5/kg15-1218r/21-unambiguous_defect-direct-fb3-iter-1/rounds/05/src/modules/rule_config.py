"""Lottery rule (prize) configuration."""

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the ordered list of prizes and validates their configuration."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []

    def is_full(self):
        return len(self.prizes) >= self.MAX_PRIZES

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError if the configuration is invalid."""
        name = str(name).strip()
        if not name:
            raise ValueError("prize name must not be empty")
        if self.is_full():
            raise ValueError(f"at most {self.MAX_PRIZES} prizes are allowed")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"prize name '{name}' already exists")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("weight rule must be 'equal', 'score' or 'tenure'")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        """Remove the prize at a zero-based index. Raises IndexError if invalid."""
        if index < 0 or index >= len(self.prizes):
            raise IndexError("prize index out of range")
        return self.prizes.pop(index)

    def move_prize(self, index, step):
        """Move a prize by step (-1 = up, +1 = down). Raises IndexError if impossible."""
        target = index + step
        if index < 0 or index >= len(self.prizes) or target < 0 or target >= len(self.prizes):
            raise IndexError("cannot move prize")
        self.prizes[index], self.prizes[target] = self.prizes[target], self.prizes[index]

    def get_prizes(self):
        """Copies of the prize configurations in draw order."""
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self):
        """A repeat-winner risk exists if a prize allowing repeat wins is followed by other prizes."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def total_items(self):
        return sum(p["quantity"] for p in self.prizes)

    def summary(self):
        """Rule summary text: prize list, total number of prizes and repeat-winner risk."""
        lines = ["Lottery Rule Summary", "-" * 60]
        for index, prize in enumerate(self.prizes, 1):
            lines.append(
                f"{index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}")
        lines.append("-" * 60)
        lines.append(f"Total number of prizes: {len(self.prizes)} "
                     f"(total items: {self.total_items()})")
        if self.has_repeat_risk():
            names = [p["name"] for p in self.prizes[:-1] if p["allow_duplicate"]]
            lines.append("WARNING: Risk of repeated winners. Winners of prize(s) "
                         f"{', '.join(names)} may win again in later prizes.")
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
