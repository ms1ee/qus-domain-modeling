"""Lottery rule configuration: prizes, weight rules, risk checks and confirmation."""


WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryRule:
    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    @property
    def total_quantity(self):
        return sum(p["quantity"] for p in self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeat-win option must be a boolean.")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        self.confirmed = False

    def move_prize(self, source_index, target_index):
        """Move a prize (0-based indexes) to change the draw order."""
        count = len(self.prizes)
        if not (0 <= source_index < count and 0 <= target_index < count):
            raise ValueError("Prize position out of range.")
        prize = self.prizes.pop(source_index)
        self.prizes.insert(target_index, prize)
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when a prize allows repeats and a later prize follows it."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def describe(self):
        lines = [
            "=== Lottery Rule Summary ===",
            f"Total prizes: {self.total_prizes}",
            "Prize list (draw order):",
        ]
        for idx, prize in enumerate(self.prizes, 1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | repeat wins allowed: {repeat}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Risk of repeated winners detected. Winners of a prize that allows "
                "repeat wins remain in the pool and may win again in later prizes."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    def confirm(self):
        if not self.prizes:
            raise ValueError("No prizes configured; cannot confirm rules.")
        self.confirmed = True

    def to_engine_prizes(self):
        """Return prize dicts in draw order for LotteryEngine."""
        return [dict(p) for p in self.prizes]
