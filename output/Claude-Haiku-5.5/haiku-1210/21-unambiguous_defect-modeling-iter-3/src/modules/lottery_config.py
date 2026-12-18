"""Lottery rule configuration: prizes, weight rules and confirmation."""


MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_EXPLANATION = (
    "Weight rules:\n"
    "  Uniform weighting : every employee has an equal chance.\n"
    "  Points weighting  : probability proportional to participation points\n"
    "                      (individual weight = individual points / total points).\n"
    "  Tenure weighting  : probability proportional to length of employment\n"
    "                      (individual weight = individual months / total months)."
)


class LotteryConfig:
    """Holds the configured prizes and whether the user confirmed them.

    Each prize is a dict with keys: "name", "quantity", "weight_rule",
    "allow_duplicate".
    """

    def __init__(self):
        self.prizes = []
        self.user_confirmed = False

    def is_full(self):
        return len(self.prizes) >= MAX_PRIZES

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if self.is_full():
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_CHOICES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeated-win setting must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.user_confirmed = False
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("Invalid prize index.")
        removed = self.prizes.pop(index)
        self.user_confirmed = False
        return removed

    def reorder(self, order):
        """Reorder prizes. `order` is a list of 1-based current positions."""
        order = list(order)
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("New order must contain every prize position exactly once.")
        self.prizes = [self.prizes[i - 1] for i in order]
        self.user_confirmed = False

    def has_repeat_risk(self):
        """A repeated win is possible when a non-final prize allows repeats,
        because its winners stay in the candidate pool for later prizes."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def total_prizes(self):
        return len(self.prizes)

    def rule_summary(self):
        lines = ["=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
        for idx, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {idx}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULE_CHOICES[prize['weight_rule']]} | "
                f"Repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()} / {MAX_PRIZES}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Winners of a prize that allows "
                "repeat wins remain in the candidate pool for later prizes."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    def confirm(self):
        if not self.prizes:
            raise ValueError("At least one prize must be configured before confirmation.")
        self.user_confirmed = True
        return True

    def to_engine_prizes(self):
        return [dict(p) for p in self.prizes]
