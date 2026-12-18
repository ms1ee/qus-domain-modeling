"""Lottery rule configuration: prizes, weighting rules, repeat-winner risk and summary."""

MAX_PRIZES = 5

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Holds and validates the prize configuration."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index):
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize number.")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def move_prize(self, index, offset):
        """Move the prize at index by offset (-1 = up, +1 = down)."""
        new_index = index + offset
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize number.")
        if not 0 <= new_index < len(self.prizes):
            raise ValueError("Cannot move the prize further in that direction.")
        self.prizes[index], self.prizes[new_index] = self.prizes[new_index], self.prizes[index]
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """Repeat winners are possible when more than one prize exists and some prize allows repeats."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def get_summary(self):
        lines = ["Lottery rule summary:"]
        if not self.prizes:
            lines.append("  (no prizes configured)")
        for pos, p in enumerate(self.prizes, 1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {pos}. {p['name']} | quantity: {p['quantity']} | "
                f"weighting: {WEIGHT_RULES[p['weight_rule']]} | repeat winners: {repeat}")
        lines.append(f"Total prizes: {len(self.prizes)} (maximum {MAX_PRIZES})")
        if self.has_repeat_winner_risk():
            lines.append("WARNING: Repeated winners are possible under the current configuration.")
        return "\n".join(lines)

    def confirm(self):
        if not self.prizes:
            raise ValueError("At least one prize must be configured before confirming.")
        self.confirmed = True
        return True

    def to_engine_prizes(self):
        """Return prizes in draw order as dicts accepted by LotteryEngine."""
        return [dict(p) for p in self.prizes]
