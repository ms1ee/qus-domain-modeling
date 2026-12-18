WEIGHT_RULE_OPTIONS = [
    ("equal", "Uniform weighting (every employee has an equal chance)"),
    ("score", "Points-based weighting (probability proportional to participation points)"),
    ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
]

VALID_WEIGHT_RULES = {key for key, _ in WEIGHT_RULE_OPTIONS}
WEIGHT_RULE_LABELS = dict(WEIGHT_RULE_OPTIONS)


class LotteryConfigurator:
    """Holds the configured prizes and produces the rule summary."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with an English message on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes can be configured.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "order": len(self.prizes) + 1,
        }
        self.prizes.append(prize)
        self.confirmed = False
        self._renumber()
        return prize

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another (changes draw order)."""
        count = len(self.prizes)
        if not (1 <= from_position <= count and 1 <= to_position <= count):
            raise ValueError(f"Positions must be between 1 and {count}.")
        prize = self.prizes.pop(from_position - 1)
        self.prizes.insert(to_position - 1, prize)
        self.confirmed = False
        self._renumber()

    def has_repeat_risk(self):
        """True if the same employee could win more than one prize."""
        return len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes)

    def build_summary(self):
        lines = ["", "========== Lottery Rule Summary =========="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append(f"Total number of prizes: {self.total_prizes}")
        lines.append("Prize list (draw order):")
        lines.append(f"  {'Order':<7}{'Prize':<18}{'Items':<7}{'Weight rule':<50}{'Repeat wins'}")
        for prize in self.prizes:
            lines.append(
                f"  {prize['order']:<7}{prize['name']:<18}{prize['quantity']:<7}"
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]:<50}"
                f"{'Allowed' if prize['allow_duplicate'] else 'Not allowed'}"
            )
        if self.has_repeat_risk():
            lines.append("WARNING: Risk of repeated winners - an employee may win more than one prize.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    def _renumber(self):
        for index, prize in enumerate(self.prizes, start=1):
            prize["order"] = index
