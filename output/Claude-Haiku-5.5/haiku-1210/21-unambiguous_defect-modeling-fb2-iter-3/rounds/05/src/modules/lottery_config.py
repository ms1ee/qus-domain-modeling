"""Lottery rule configuration: prizes, weighting rules and rule summary."""

from modules.lottery_engine import MAX_PRIZES, WEIGHT_RULES

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryConfiguration:
    """Stores the ordered list of prizes and the confirmation state."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    @property
    def repeat_winner_risk(self):
        """True if any prize allows repeated wins (repeated winners are possible)."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError on invalid or duplicate configuration."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "display_order": len(self.prizes) + 1,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another and renumber display order."""
        count = len(self.prizes)
        if not (1 <= from_position <= count and 1 <= to_position <= count):
            raise ValueError("Prize position out of range.")
        prize = self.prizes.pop(from_position - 1)
        self.prizes.insert(to_position - 1, prize)
        self._renumber()
        self.confirmed = False

    def reset(self):
        self.prizes = []
        self.confirmed = False

    def confirm(self):
        self.confirmed = True

    def _renumber(self):
        for index, prize in enumerate(self.prizes, start=1):
            prize["display_order"] = index

    def summary_text(self):
        """Return the rule summary shown before the draw."""
        lines = ["=== Lottery Rule Summary ===", f"Total prizes: {self.total_prizes}"]
        if not self.prizes:
            lines.append("No prizes configured.")
        for prize in self.prizes:
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['display_order']}. {prize['name']} - quantity: {prize['quantity']}, "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]}, repeated wins: {repeat}"
            )
        if self.repeat_winner_risk:
            lines.append("WARNING: Repeated winners are possible for at least one prize.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)
