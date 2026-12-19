"""Lottery rule configuration: prizes, weighting rules and repeat-win settings."""


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Holds the ordered list of prizes and the confirmation state."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def confirmed(self):
        return self._confirmed

    @property
    def total_prizes(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Returns a copy of the stored prize dict."""
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("Prize name cannot be empty.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise RuleConfigError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if any(prize["name"].casefold() == name.casefold() for prize in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_DESCRIPTIONS:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        self._confirmed = False
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        self._check_index(index)
        removed = self._prizes.pop(index)
        self._confirmed = False
        return dict(removed)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another (changes draw order)."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._confirmed = False

    def get_prizes(self):
        """Prizes in draw order, as dict copies."""
        return [dict(prize) for prize in self._prizes]

    def has_repeat_winner_risk(self):
        """True when more than one prize exists and at least one allows repeat wins."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def confirm(self):
        """Confirm the configuration so that the draw may start."""
        if not self._prizes:
            raise RuleConfigError("At least one prize must be configured before confirming.")
        self._confirmed = True
        return True

    def summary_text(self):
        """Rule summary: prize list, total number of prizes and repeat-winner risk."""
        if not self._prizes:
            return "No prizes configured."
        lines = ["=== Lottery Rule Summary (draw order) ==="]
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULE_DESCRIPTIONS[prize['weight_rule']]} | "
                f"Repeat wins: {repeat}")
        lines.append(f"Total number of prizes: {self.total_prizes} (max {self.MAX_PRIZES})")
        if self.has_repeat_winner_risk():
            lines.append("WARNING: Repeated winners are possible. Some employees may win "
                         "more than one prize.")
        else:
            lines.append("Repeated-winner risk: none detected.")
        return "\n".join(lines)

    def _check_index(self, index):
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Prize number is out of range.")
