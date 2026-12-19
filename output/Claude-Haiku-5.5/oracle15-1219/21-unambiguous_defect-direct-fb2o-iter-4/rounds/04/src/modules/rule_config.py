"""Lottery rule configuration: prizes, weighting rules and repeat-win settings."""


MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes configured by the user."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def total_prizes(self):
        return len(self._prizes)

    def total_items(self):
        return sum(p["quantity"] for p in self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate=False):
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise RuleConfigError("Invalid weight rule.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize index.")
        return self._prizes.pop(index)

    def move_prize(self, src, dst):
        """Move the prize from zero-based index src to zero-based index dst."""
        n = len(self._prizes)
        if not (0 <= src < n and 0 <= dst < n):
            raise RuleConfigError("Invalid prize index.")
        prize = self._prizes.pop(src)
        self._prizes.insert(dst, prize)

    def has_duplicate_risk(self):
        """
        A repeated-winner risk exists when a prize that allows repeated wins
        is followed by at least one other prize, so its winners may win again.
        """
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def to_engine_prizes(self):
        """Return prize dicts in the format expected by LotteryEngine."""
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self._prizes
        ]

    def summary_lines(self):
        lines = ["Prize list (draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for i, p in enumerate(self._prizes, start=1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {i}. {p['name']} | items: {p['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"repeated wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()}")
        lines.append(f"Total number of winning slots: {self.total_items()}")
        if self.has_duplicate_risk():
            lines.append(
                "WARNING: Risk of repeated winners - a prize allowing repeated wins "
                "is followed by other prizes, so winners may be drawn again."
            )
        return lines
