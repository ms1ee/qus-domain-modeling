"""Lottery rule configuration: prizes, weighting rules and confirmation."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_EXPLANATIONS = {
    "equal": "every employee has an equal chance",
    "score": "probability proportional to participation points",
    "tenure": "probability proportional to length of employment",
}


class PrizeConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class LotteryConfiguration:
    """Holds the ordered list of prizes and the user confirmation state."""

    def __init__(self, max_prizes=MAX_PRIZES):
        self.max_prizes = max_prizes
        self.prizes = []
        self.user_confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize to the end of the draw order."""
        name = (name or "").strip()
        if not name:
            raise PrizeConfigError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self.prizes):
            raise PrizeConfigError("Prize name '" + name + "' already exists.")
        if len(self.prizes) >= self.max_prizes:
            raise PrizeConfigError("A maximum of " + str(self.max_prizes) + " prizes is allowed.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise PrizeConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise PrizeConfigError("Unknown weight rule: " + str(weight_rule))
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        self.user_confirmed = False
        return prize

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise PrizeConfigError("Invalid prize number.")
        removed = self.prizes.pop(index)
        self.user_confirmed = False
        return removed

    def move_prize(self, from_index, to_index):
        """Move a prize to a new position in the draw order (0-based indexes)."""
        count = len(self.prizes)
        if from_index < 0 or from_index >= count or to_index < 0 or to_index >= count:
            raise PrizeConfigError("Invalid prize number.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self.user_confirmed = False

    def has_repeat_risk(self):
        """True when repeated winners are possible across multiple prizes."""
        return self.total_prizes > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def confirm(self):
        if not self.prizes:
            raise PrizeConfigError("At least one prize must be configured.")
        self.user_confirmed = True

    def to_engine_prizes(self):
        """Prize dicts in the format expected by LotteryEngine.execute_lottery."""
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self.prizes
        ]

    def rule_summary(self):
        lines = [
            "=== Lottery Rule Summary ===",
            "Total prizes: {0} (maximum {1})".format(self.total_prizes, self.max_prizes),
            "Draw order:",
        ]
        if not self.prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                "  {0}. {1} | items: {2} | weighting: {3} | repeat wins: {4}".format(
                    index,
                    prize["name"],
                    prize["quantity"],
                    WEIGHT_RULE_LABELS[prize["weight_rule"]],
                    repeat_text,
                )
            )
        lines.append("Weighting rules:")
        lines.append("  Uniform weighting: every employee has an equal chance.")
        lines.append("  Points-based weighting: weight = points / total points.")
        lines.append("  Tenure-based weighting: weight = months / total months.")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Some prizes allow repeated wins, so the same employee may win more than one prize."
            )
        return "\n".join(lines)
