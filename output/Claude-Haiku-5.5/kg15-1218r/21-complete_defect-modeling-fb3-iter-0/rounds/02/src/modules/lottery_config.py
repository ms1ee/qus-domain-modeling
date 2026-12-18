"""Lottery rule configuration: prizes, weighting rules and ordering."""


class LotteryConfig:
    """Stores up to 5 prizes and their draw rules."""

    MAX_PRIZES = 5
    RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }
    RULE_DESCRIPTIONS = {
        "equal": "every employee has an equal chance",
        "score": "probability proportional to participation points (w = points / total points)",
        "tenure": "probability proportional to length of employment (w = months / total months)",
    }

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError on invalid configuration."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name must be unique: '{name}' already exists.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "order": len(self._prizes) + 1,
        })
        self.confirmed = False

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another (adjusts draw order)."""
        count = len(self._prizes)
        for position in (from_position, to_position):
            if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= count:
                raise ValueError(f"Position must be between 1 and {count}.")
        prize = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, prize)
        self._renumber()
        self.confirmed = False

    def _renumber(self):
        for index, prize in enumerate(self._prizes, start=1):
            prize["order"] = index

    def repeat_winner_risk(self):
        """A repeated-winner risk exists when repeats are allowed and several prizes are drawn."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def to_engine_prizes(self):
        """Return prizes in draw order as dicts accepted by LotteryEngine."""
        ordered = sorted(self._prizes, key=lambda p: p["order"])
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
                "order": p["order"],
            }
            for p in ordered
        ]

    def summary_text(self):
        """Build the rule summary shown before the draw starts."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)

        lines.append(f"Total prizes: {self.total_prizes}")
        lines.append("Prize order:")
        for prize in self.to_engine_prizes():
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['order']}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {self.RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat_text}"
            )
        rules_used = sorted({p["weight_rule"] for p in self._prizes})
        lines.append("Weighting rules:")
        for rule in rules_used:
            lines.append(f"  - {self.RULE_LABELS[rule]}: {self.RULE_DESCRIPTIONS[rule]}")
        if self.repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible - some prizes allow repeat wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)
