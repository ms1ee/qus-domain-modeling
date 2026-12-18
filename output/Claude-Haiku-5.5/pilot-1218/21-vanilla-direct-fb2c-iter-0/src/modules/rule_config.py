"""Lottery rule (prize) configuration."""

VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
MAX_PRIZES = 5


class RuleConfigurator:
    """Holds the configured prizes and produces rule summaries."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a message if the input is invalid."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")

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
        self._check_index(index)
        del self._prizes[index]

    def move_prize(self, source, destination):
        """Move a prize from one 0-based position to another."""
        self._check_index(source)
        self._check_index(destination)
        prize = self._prizes.pop(source)
        self._prizes.insert(destination, prize)

    def clear(self):
        self._prizes = []

    def get_prizes(self):
        """Return copies of the prize configurations in draw order."""
        return [dict(prize) for prize in self._prizes]

    def has_repeat_risk(self):
        """True if any prize allows repeated wins (winners may win again later)."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def build_summary(self, employee_count):
        """Return the rule summary text shown before the draw."""
        lines = ["", "========== Rule Summary =========="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)

        total_quantity = 0
        for index, prize in enumerate(self._prizes, start=1):
            total_quantity += prize["quantity"]
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {total_quantity}")

        if total_quantity > employee_count:
            lines.append(
                f"Warning: total items ({total_quantity}) exceed employee count "
                f"({employee_count}); some prizes may not be drawn."
            )
        if self.has_repeat_risk():
            lines.append(
                "Risk warning: repeated winners are possible. Winners of prizes that allow "
                "repeated wins stay in the candidate pool and may win again."
            )
        lines.append("")
        return "\n".join(lines)

    def _check_index(self, index):
        if not isinstance(index, int) or index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize position.")
