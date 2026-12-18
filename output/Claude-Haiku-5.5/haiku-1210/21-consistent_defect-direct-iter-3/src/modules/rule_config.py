"""Lottery rule configuration: prizes, weight rules and repeat-win policy."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_RULE_LABELS = {rule: label for rule, label in WEIGHT_RULE_OPTIONS.values()}


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(prize) for prize in self._prizes]

    def __len__(self):
        return len(self._prizes)

    def is_full(self):
        return len(self._prizes) >= MAX_PRIZES

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating its settings. Returns the new prize."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name already exists: {name}")
        if self.is_full():
            raise ValueError(f"Maximum of {MAX_PRIZES} prizes reached.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        return dict(self._prizes.pop(index))

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if not 0 <= from_index < len(self._prizes):
            raise ValueError("Invalid source prize index.")
        if not 0 <= to_index < len(self._prizes):
            raise ValueError("Invalid target prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_repeat_risk(self):
        """True if a later prize allows people who already won to win again."""
        return any(prize["allow_duplicate"] for prize in self._prizes[1:])

    def summary_text(self):
        """Return a human-readable rule summary."""
        if not self._prizes:
            return "No prizes configured."
        lines = [f"Total number of prizes: {len(self._prizes)}", "Prize list:"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} - quantity: {prize['quantity']}, "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]}, "
                f"repeated wins: {repeat}"
            )
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Some prizes allow "
                "employees who already won to win again."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)
