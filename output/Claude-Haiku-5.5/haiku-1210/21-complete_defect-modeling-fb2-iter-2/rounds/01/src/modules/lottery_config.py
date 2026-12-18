"""Lottery rule configuration: prizes, weight rules, ordering and summaries."""


WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryConfiguration:
    """Holds the configured prizes (maximum 5) and the confirmation state."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_repeat):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_repeat),
            "order": len(self.prizes) + 1,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def remove_prize(self, index):
        """Remove the prize at a zero-based index."""
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize position.")
        removed = self.prizes.pop(index)
        self._renumber()
        self.confirmed = False
        return removed

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another."""
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("Invalid prize position.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self._renumber()
        self.confirmed = False

    def _renumber(self):
        for position, prize in enumerate(self.prizes, start=1):
            prize["order"] = position

    def to_engine_prizes(self):
        """Return prize dicts in draw order, in the format expected by LotteryEngine."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in sorted(self.prizes, key=lambda p: p["order"])
        ]

    def has_repeat_risk(self):
        """True if any prize allows repeated wins, so the same person may win again."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    def confirm(self):
        self.confirmed = True

    def summary_text(self):
        lines = ["--- Lottery Rule Summary ---"]
        if not self.prizes:
            lines.append("No prizes configured.")
        for prize in sorted(self.prizes, key=lambda p: p["order"]):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"{prize['order']}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeated wins allowed: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        return "\n".join(lines)
