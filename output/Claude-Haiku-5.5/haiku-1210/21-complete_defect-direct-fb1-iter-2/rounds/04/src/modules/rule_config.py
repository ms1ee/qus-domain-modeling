"""Lottery rule configuration: prizes, ordering and summary."""


MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError when the configuration is invalid."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"Maximum of {MAX_PRIZES} prizes allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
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
        """Remove the prize at the 0-based index."""
        self._check_index(index)
        return dict(self._prizes.pop(index))

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(p) for p in self._prizes]

    def prize_count(self):
        return len(self._prizes)

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """True if a prize allows winners to win again in a later prize."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def build_summary(self):
        """Return a text summary of the prize list and risk warnings."""
        lines = ["", "========== Lottery Rule Summary =========="]
        if not self._prizes:
            lines.append("No prizes configured.")
        for position, prize in enumerate(self._prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{position}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        lines.append("Weighting explanation:")
        lines.append("  Uniform: every employee has an equal chance.")
        lines.append("  Points: probability proportional to participation points "
                     "(weight = individual points / total points).")
        lines.append("  Tenure: probability proportional to length of employment "
                     "(weight = individual months / total months).")
        if self.has_repeat_risk():
            lines.append("WARNING: Repeated winners are possible. Some prizes allow past winners "
                         "to be drawn again in later prizes.")
        lines.append("===========================================")
        return "\n".join(lines)
