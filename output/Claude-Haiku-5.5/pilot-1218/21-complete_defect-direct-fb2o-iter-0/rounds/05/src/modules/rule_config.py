"""Lottery rule configuration: prizes, weight rules and repeat-win settings."""


MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = [
    ("equal", "Uniform weighting (equal chance for everyone)"),
    ("score", "Points-based weighting (probability proportional to points)"),
    ("tenure", "Tenure-based weighting (probability proportional to months of employment)"),
]
WEIGHT_RULE_LABELS = dict(WEIGHT_RULE_OPTIONS)


class RuleError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of configured prizes."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise RuleError("Prize name cannot be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise RuleError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise RuleError(f"Prize name '{name}' already exists; names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise RuleError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise RuleError("Invalid prize position.")
        return self.prizes.pop(index)

    def move_prize(self, from_index, to_index):
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise RuleError("Invalid prize position.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def get_prizes(self):
        return [dict(p) for p in self.prizes]

    def total_quantity(self):
        return sum(p["quantity"] for p in self.prizes)

    def repeat_risk_prizes(self):
        """Prizes allowing repeat wins that are followed by at least one other prize."""
        last = len(self.prizes) - 1
        return [
            p["name"]
            for i, p in enumerate(self.prizes)
            if p["allow_duplicate"] and i < last
        ]

    def prize_list_lines(self):
        if not self.prizes:
            return ["  (no prizes configured)"]
        lines = []
        for idx, p in enumerate(self.prizes, start=1):
            lines.append(
                f"  {idx}. {p['name']} | items: {p['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[p['weight_rule']].split(' (')[0]} | "
                f"repeat allowed: {'Yes' if p['allow_duplicate'] else 'No'}"
            )
        return lines

    def summary_lines(self):
        lines = ["=== Rule Summary ==="]
        lines.append("Prize list (draw order):")
        lines.extend(self.prize_list_lines())
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        risky = self.repeat_risk_prizes()
        if risky:
            lines.append(
                "WARNING: Risk of repeated winners. Prize(s) "
                + ", ".join(risky)
                + " allow repeated wins and are followed by other prizes; "
                "the same employee may win more than one prize."
            )
        return lines
