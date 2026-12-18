"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Stores the ordered list of prizes for a draw."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise RuleConfigError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists; names must be unique.")
        if len(self.prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("allow_duplicate must be a boolean.")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, src_index, dst_index):
        n = len(self.prizes)
        if not (0 <= src_index < n) or not (0 <= dst_index < n):
            raise RuleConfigError("Invalid prize position.")
        prize = self.prizes.pop(src_index)
        self.prizes.insert(dst_index, prize)

    def remove_prize(self, index):
        if not (0 <= index < len(self.prizes)):
            raise RuleConfigError("Invalid prize number.")
        return self.prizes.pop(index)

    def has_duplicate_risk(self):
        """Repeated winners are possible when several prizes exist and some allow repeats."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def to_list(self):
        return [dict(p) for p in self.prizes]

    def summary_text(self):
        if not self.prizes:
            return "No prizes configured."
        lines = []
        for i, p in enumerate(self.prizes, 1):
            lines.append(
                f"  {i}. {p['name']} | items: {p['quantity']} | "
                f"weight: {WEIGHT_RULES[p['weight_rule']]} | "
                f"repeat wins allowed: {'yes' if p['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append("Weighting: uniform = equal chance; points = points / total points; "
                     "tenure = months / total months.")
        return "\n".join(lines)
