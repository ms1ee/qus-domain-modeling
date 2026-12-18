"""Lottery rule configuration: prizes, weight rules, risk assessment."""

MAX_PRIZES = 5

WEIGHT_RULES = ("equal", "score", "tenure")

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_DESCRIPTIONS = {
    "equal": "every employee has an equal chance (weight = 1 / N)",
    "score": "probability proportional to participation points (weight = points / total points)",
    "tenure": "probability proportional to length of employment (weight = months / total months)",
}


class RuleConfigurator:
    """Collects and validates the prize configuration of a lottery."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self) -> list:
        return [dict(p) for p in self._prizes]

    def is_full(self) -> bool:
        return len(self._prizes) >= MAX_PRIZES

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if self.is_full():
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("Repeated-win setting must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize position.")
        del self._prizes[index]
        self.confirmed = False

    def move_prize(self, source: int, destination: int) -> None:
        """Move a prize from one zero-based position to another."""
        n = len(self._prizes)
        if not (0 <= source < n and 0 <= destination < n):
            raise ValueError("Invalid prize position.")
        prize = self._prizes.pop(source)
        self._prizes.insert(destination, prize)
        self.confirmed = False

    def risk_of_repeated_winners(self) -> bool:
        """Repeated winners are possible when several prizes exist and any allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self) -> str:
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, p in enumerate(self._prizes, start=1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {p['name']} | items: {p['quantity']} | "
                f"weighting: {WEIGHT_LABELS[p['weight_rule']]} | repeated wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.risk_of_repeated_winners():
            lines.append(
                "WARNING: Risk of repeated winners - some prizes allow repeated wins, "
                "so one employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    def print_summary(self) -> None:
        print(self.summary_text())

    def to_prizes(self) -> list:
        """Prize dicts in the format expected by LotteryEngine.execute_lottery."""
        return self.prizes
