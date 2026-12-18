"""Lottery rule configuration: prizes, weighting rules and rule summary."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "Uniform weighting: every employee has an equal chance.",
    "score": "Points-based weighting: probability proportional to participation points "
             "(individual weight = individual points / total points).",
    "tenure": "Tenure-based weighting: probability proportional to length of employment "
              "(individual weight = individual months / total months).",
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


class PrizeConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class LotteryConfigurator:
    """Holds the prize list and lottery rule settings."""

    def __init__(self):
        self._prizes = []
        self._user_confirmed = False

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    @property
    def user_confirmed(self):
        return self._user_confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise PrizeConfigError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise PrizeConfigError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise PrizeConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise PrizeConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_DESCRIPTIONS:
            raise PrizeConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "order": len(self._prizes) + 1,
        })
        self._user_confirmed = False

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise PrizeConfigError("Invalid prize number.")
        del self._prizes[index]
        self._renumber()
        self._user_confirmed = False

    def move_prize(self, index, direction):
        """Move a prize up or down. direction: 'up' or 'down'."""
        if not 0 <= index < len(self._prizes):
            raise PrizeConfigError("Invalid prize number.")
        if direction == "up":
            target = index - 1
        elif direction == "down":
            target = index + 1
        else:
            raise PrizeConfigError("Direction must be 'up' or 'down'.")
        if not 0 <= target < len(self._prizes):
            raise PrizeConfigError("Prize cannot be moved further in that direction.")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        self._renumber()
        self._user_confirmed = False

    def _renumber(self):
        for position, prize in enumerate(self._prizes, start=1):
            prize["order"] = position

    def has_repeat_winner_risk(self):
        """A repeated winner is possible when a prize allowing repeats is followed by another prize."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def to_engine_prizes(self):
        """Prize dictionaries in draw order, in the format expected by LotteryEngine."""
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self._prizes
        ]

    def confirm(self):
        if not self._prizes:
            raise PrizeConfigError("No prizes configured.")
        self._user_confirmed = True

    def build_summary(self):
        lines = ["Rule summary:"]
        for prize in self._prizes:
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['order']}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)} (max {MAX_PRIZES})")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Risk of repeated winners - a prize allows repeat wins and "
                "later prizes may select the same employees."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)
