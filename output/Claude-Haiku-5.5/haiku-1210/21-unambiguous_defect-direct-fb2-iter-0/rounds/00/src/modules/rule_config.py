"""Lottery rule configuration: prizes, ordering and summary."""


class RuleConfig:
    """Manages the ordered list of prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError on invalid configuration."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeated-win setting must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        return self._prizes.pop(index)

    def move_prize(self, index, up=True):
        """Move a prize one position up or down. Returns True if moved."""
        target = index - 1 if up else index + 1
        if not (0 <= index < len(self._prizes) and 0 <= target < len(self._prizes)):
            return False
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        return True

    def get_prizes(self):
        return [dict(p) for p in self._prizes]

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible when several prizes exist and some allow repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self, headcount):
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        if self.has_repeat_risk():
            lines.append("WARNING: Risk of repeated winners - a person may win more than one prize.")
        if headcount is not None and self.total_quantity() > headcount:
            lines.append("WARNING: Total number of items exceeds the number of employees.")
        return "\n".join(lines)
