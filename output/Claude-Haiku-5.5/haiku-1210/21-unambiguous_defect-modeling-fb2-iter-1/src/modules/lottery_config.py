"""Lottery rule configuration: prizes, weighting rules and rule summary."""

WEIGHT_RULES = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

MAX_PRIZES = 5


class LotteryConfigurator:
    """Holds the ordered list of prizes and their draw rules."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists. Prize names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "draw_order": len(self._prizes) + 1,
        }
        self._prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index):
        self._check_index(index)
        removed = self._prizes.pop(index)
        self._renumber()
        self.confirmed = False
        return dict(removed)

    def move_prize(self, index, step):
        """Move the prize at index by step (-1 = up, +1 = down)."""
        self._check_index(index)
        if step not in (-1, 1):
            raise ValueError("Step must be -1 (up) or 1 (down).")
        target = index + step
        if target < 0 or target >= len(self._prizes):
            raise ValueError("Cannot move the prize further in that direction.")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        self._renumber()
        self.confirmed = False

    def get_prizes(self):
        return [dict(p) for p in self._prizes]

    def has_repeat_winner_risk(self):
        """Repeated winners are possible when a prize allows repeats and there are several prizes."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def confirm(self):
        if not self._prizes:
            raise ValueError("No prizes configured.")
        self.confirmed = True

    def clear(self):
        self._prizes = []
        self.confirmed = False

    def rule_summary(self):
        lines = ["=== Lottery Rule Summary ==="]
        lines.append(f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})")
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append("Prize list (in draw order):")
        for prize in self._prizes:
            repeat_text = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {prize['draw_order']}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULES[prize['weight_rule']]} | Repeated wins allowed: {repeat_text}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Some prizes allow repeated wins, "
                "so an employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    def _check_index(self, index):
        if not isinstance(index, int) or index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize number.")

    def _renumber(self):
        for position, prize in enumerate(self._prizes, start=1):
            prize["draw_order"] = position
