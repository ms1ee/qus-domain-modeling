"""Lottery rule configuration: prizes, weighting rules and summary."""


class LotteryConfig:
    """Holds the configured prizes and produces the rule summary."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeated-win option must be a boolean value.")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        if index < 0 or index >= len(self._prizes):
            raise IndexError("Prize index out of range.")
        del self._prizes[index]

    def move_prize(self, from_index, to_index):
        if not (0 <= from_index < len(self._prizes)) or not (0 <= to_index < len(self._prizes)):
            raise IndexError("Prize index out of range.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self):
        return [dict(prize) for prize in self._prizes]

    def is_empty(self):
        return not self._prizes

    def total_prizes(self):
        return len(self._prizes)

    def total_items(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self):
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def format_summary(self):
        lines = ["", "===== Lottery Rule Summary ====="]
        if not self._prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {self.WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()}")
        lines.append(f"Total number of items: {self.total_items()}")
        if self.has_repeat_risk():
            lines.append("Risk of repeated winners: YES (some prizes allow repeated wins).")
        else:
            lines.append("Risk of repeated winners: NO (winners are removed from the pool).")
        lines.append("")
        return "\n".join(lines)
