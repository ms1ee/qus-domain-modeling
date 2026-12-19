"""Lottery rule configuration: prizes, weighting rules and summary."""


RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

MAX_PRIZES = 5


class RuleConfig:
    """Stores configured prizes and whether the configuration is confirmed."""

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def confirmed(self) -> bool:
        return self._confirmed

    def get_prizes(self) -> list:
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    @property
    def prizes(self) -> list:
        return self.get_prizes()

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        """Add a prize. Raises ValueError with a descriptive message on invalid input."""
        name = str(name).strip()
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists. Names must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in RULE_LABELS:
            raise ValueError("Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        self._confirmed = False
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        del self._prizes[index]
        self._confirmed = False

    def move_prize(self, index: int, direction: str) -> None:
        """Move the prize at zero-based index up ('u') or down ('d') in draw order."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        direction = direction.lower()
        if direction == "u":
            if index == 0:
                raise ValueError("This prize is already first.")
            target = index - 1
        elif direction == "d":
            if index == len(self._prizes) - 1:
                raise ValueError("This prize is already last.")
            target = index + 1
        else:
            raise ValueError("Direction must be 'u' (up) or 'd' (down).")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]

    def has_repeat_risk(self) -> list:
        """Return names of prizes whose winners may win again in later prizes."""
        return [prize["name"] for prize in self._prizes if prize["allow_duplicate"]]

    def summary_text(self) -> str:
        """Return the rule summary: prize list, total count and repeat-winner risk."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for position, prize in enumerate(self._prizes, start=1):
            repeat_text = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"{position}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        risky = self.has_repeat_risk()
        if risky:
            lines.append(
                "WARNING: Repeated winners are possible. Winners of these prizes may "
                "win again in later prizes: " + ", ".join(risky)
            )
        else:
            lines.append("No repeated-winner risk: winners are removed from later prizes.")
        return "\n".join(lines)

    def confirm(self) -> None:
        """Confirm the configured rules so the draw can start."""
        if not self._prizes:
            raise ValueError("No prizes configured.")
        self._confirmed = True

    def clear(self) -> None:
        """Remove all prizes and reset confirmation."""
        self._prizes = []
        self._confirmed = False
