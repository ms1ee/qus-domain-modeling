"""Lottery rule configuration: prizes, weighting rules, order, and summary."""


class LotteryConfig:
    """Manages the ordered list of prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the prize list in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize at the end of the draw order. Raises ValueError on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name already exists: {name}")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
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
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize position.")
        del self._prizes[index]

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("Invalid prize position.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_repeat_risk(self):
        """
        True if some winner may be drawn again: a prize allowing repeats is followed
        by a later prize that also allows repeats (its winners stay in the pool).
        """
        seen_repeatable = False
        for prize in self._prizes:
            if prize["allow_duplicate"]:
                if seen_repeatable:
                    return True
                seen_repeatable = True
        return False

    def summary(self):
        """Return the rule summary text."""
        lines = [
            "Lottery Rule Summary",
            "-" * 60,
            f"Total prizes: {len(self._prizes)} (maximum {self.MAX_PRIZES})",
        ]
        if not self._prizes:
            lines.append("  No prizes configured.")
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {self.WEIGHT_RULES[prize['weight_rule']]} | Repeat wins: {repeat}"
            )
        if self.has_repeat_risk():
            lines.append("WARNING: Under this configuration, some winners may be drawn "
                         "more than once (repeat winners are possible).")
        return "\n".join(lines)
