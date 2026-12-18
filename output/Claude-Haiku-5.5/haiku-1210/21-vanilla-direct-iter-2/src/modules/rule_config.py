"""Lottery rule configuration: prizes, weighting rules and summaries."""


WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

MAX_PRIZES = 5


class RuleConfig:
    """Stores the configured prizes in order."""

    def __init__(self):
        self._prizes = []

    def __len__(self):
        return len(self._prizes)

    @property
    def prizes(self):
        """Return a copy of the prize list in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a message on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"Maximum of {MAX_PRIZES} prizes allowed.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name already exists: {name}")

        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Number of items must be a positive integer.")
        if quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")

        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")

        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if index < 0 or index >= len(self._prizes):
            raise IndexError("Invalid prize position.")
        self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise IndexError("Invalid prize position.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def repeat_risk_warnings(self):
        """Return warnings about possible repeated winners."""
        warnings = []
        duplicate_prizes = [p["name"] for p in self._prizes if p["allow_duplicate"]]
        if duplicate_prizes and len(self._prizes) > 1:
            warnings.append(
                "Repeated winners are possible: prizes allowing repeat wins: "
                + ", ".join(duplicate_prizes)
                + ". The same employee may win more than one prize."
            )
        return warnings

    def summary(self, employee_count=None):
        """Return the rule summary text."""
        lines = ["\n=== Lottery Rule Summary ===", "Prize list:"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat allowed: {repeat_text}"
            )
        total_items = sum(p["quantity"] for p in self._prizes)
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {total_items}")
        if employee_count is not None and total_items > employee_count and not any(
            p["allow_duplicate"] for p in self._prizes
        ):
            lines.append(
                f"WARNING: total items ({total_items}) exceed employees ({employee_count}); "
                "some prizes cannot be fully drawn."
            )
        return "\n".join(lines)
