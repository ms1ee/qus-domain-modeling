"""Lottery rule (prize) configuration."""


class RuleConfigurator:
    MAX_PRIZES = 5
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes can be configured.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_LABELS:
            raise ValueError("Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize index.")
        return self._prizes.pop(index)

    def reorder(self, new_order):
        """new_order: list of 0-based indices forming a permutation of current prizes."""
        if sorted(new_order) != list(range(len(self._prizes))):
            raise ValueError("New order must include every prize exactly once.")
        self._prizes = [self._prizes[i] for i in new_order]

    def has_repeat_risk(self):
        """True if winners of an earlier prize may also win a later prize."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def to_engine_prizes(self):
        return [dict(p) for p in self._prizes]

    def summary_text(self):
        lines = ["Lottery Rule Summary", f"Total number of prizes: {len(self._prizes)}"]
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        return "\n".join(lines)
