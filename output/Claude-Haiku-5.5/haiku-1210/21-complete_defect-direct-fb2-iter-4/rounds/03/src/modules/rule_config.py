"""Lottery rule (prize) configuration."""


class PrizeConfigError(Exception):
    """Raised when a prize configuration is invalid."""


WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Stores and validates prize configurations."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    @property
    def confirmed(self):
        return self._confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field."""
        name = str(name).strip()
        if not name:
            raise PrizeConfigError("Prize name cannot be empty.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise PrizeConfigError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self._prizes):
            raise PrizeConfigError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise PrizeConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise PrizeConfigError("Weight rule must be 'equal', 'score', or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise PrizeConfigError("allow_duplicate must be a boolean.")

        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        self._confirmed = False

    def remove_prize(self, index):
        """Remove the prize at the zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise PrizeConfigError("Invalid prize index.")
        del self._prizes[index]
        self._confirmed = False

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another (adjusts draw order)."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise PrizeConfigError("Invalid prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._confirmed = False

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible when at least two prizes exist and a prize allows repeats."""
        return len(self._prizes) >= 2 and any(prize["allow_duplicate"] for prize in self._prizes)

    def confirm(self):
        if not self._prizes:
            raise PrizeConfigError("No prizes configured.")
        self._confirmed = True

    def build_summary(self, employee_count=None):
        """Return the rule summary text."""
        if not self._prizes:
            return "No prizes configured."

        lines = ["=== Lottery Rule Summary ===", "Prize list (draw order):"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of items: {self.total_quantity()}")

        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners. Prizes allowing repeats may select "
                "employees who have already won another prize."
            )
        if employee_count is not None and self.total_quantity() > employee_count:
            lines.append(
                f"WARNING: Total number of items ({self.total_quantity()}) exceeds the "
                f"number of employees ({employee_count})."
            )
        return "\n".join(lines)
