"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the configured prizes in draw order."""

    def __init__(self):
        self._prizes = []

    def __len__(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"Maximum of {MAX_PRIZES} prizes allowed.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize number.")
        del self._prizes[index]

    def move_prize(self, index, new_index):
        size = len(self._prizes)
        if not (0 <= index < size) or not (0 <= new_index < size):
            raise ValueError("Invalid prize number.")
        prize = self._prizes.pop(index)
        self._prizes.insert(new_index, prize)

    def clear(self):
        self._prizes = []

    def get_prizes(self):
        return [dict(p) for p in self._prizes]

    def has_repeat_risk(self):
        """Repeated winners are possible when a prize allows repeats and there are several prizes."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def format_summary(self):
        lines = ["=== Lottery Rules ===", f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        if self.has_repeat_risk():
            lines.append("Repeat-winner risk: YES (some prizes allow repeated wins)")
        else:
            lines.append("Repeat-winner risk: NO")
        return "\n".join(lines)
