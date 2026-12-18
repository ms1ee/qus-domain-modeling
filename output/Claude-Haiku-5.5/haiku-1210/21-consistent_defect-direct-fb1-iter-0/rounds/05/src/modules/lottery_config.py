"""Lottery rule configuration: prizes, weight rules and duplicate-win settings."""


class LotteryConfig:
    """Holds the ordered list of prizes configured by the user."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting (inversely proportional to points)",
        "tenure": "Tenure-based weighting (proportional to length of employment)",
    }

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    def is_empty(self):
        return not self._prizes

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError if any setting is invalid."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Prize name cannot be empty.")
        name = name.strip()
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists. Names must be unique.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes can be configured.")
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

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        self._check_index(index)
        return dict(self._prizes.pop(index))

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another (changes draw order)."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        return self.prizes

    def _check_index(self, index):
        if not isinstance(index, int) or not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize position.")

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible if more than one prize exists and any prize allows duplicates."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self):
        """Return the rule summary as display lines."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return lines
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {self.WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total items: {self.total_quantity()}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible because some prizes allow repeat wins "
                "and there is more than one prize."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return lines
