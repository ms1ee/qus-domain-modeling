"""Lottery rule configuration: prizes, weighting rules and rule summary."""


class RuleConfig:
    """Manages up to five prizes and the lottery rule summary."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }
    PRIZE_COLORS = {1: "red", 2: "blue", 3: "green"}

    def __init__(self):
        self.prizes = []
        self.user_confirmed = False

    def reset(self):
        self.prizes = []
        self.user_confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists. Names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeat-win option must be a boolean.")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "draw_order": len(self.prizes) + 1,
        })
        self.user_confirmed = False

    def reorder(self, new_order):
        """new_order: list of 1-based prize positions, e.g. [2, 1, 3]."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("New order must contain every prize position exactly once.")
        self.prizes = [self.prizes[i - 1] for i in new_order]
        self._refresh_draw_order()
        self.user_confirmed = False

    def _refresh_draw_order(self):
        for index, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = index

    def display_color_of(self, position):
        return self.PRIZE_COLORS.get(position, "default")

    def repeat_winner_risk(self):
        """A repeat winner is possible when a prize allows repeats and another prize exists."""
        return any(p["allow_duplicate"] for p in self.prizes) and len(self.prizes) > 1

    def to_engine_prizes(self):
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self.prizes
        ]

    def confirm(self):
        if not self.prizes:
            raise ValueError("No prizes configured.")
        self.user_confirmed = True

    def summary(self):
        if not self.prizes:
            return "No prizes configured."
        lines = ["=== Lottery Rule Summary ==="]
        for position, p in enumerate(self.prizes, start=1):
            repeat_text = "Yes" if p["allow_duplicate"] else "No"
            lines.append(
                f"{position}. {p['name']} | Items: {p['quantity']} | "
                f"Weighting: {self.WEIGHT_RULES[p['weight_rule']]} | "
                f"Repeat wins allowed: {repeat_text} | Color: {self.display_color_of(position)}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.repeat_winner_risk():
            lines.append("WARNING: Risk of repeated winners - some employees may win more than one prize.")
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
