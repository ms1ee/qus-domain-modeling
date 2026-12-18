"""Lottery rule configuration: prizes, weighting rules and confirmation."""

from utils.console import prompt, prompt_int, prompt_yes_no

MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")

WEIGHT_RULE_CHOICES = {
    "1": ("equal", "Uniform weighting - every employee has an equal chance"),
    "2": ("score", "Points-based weighting - probability inversely proportional to participation points"),
    "3": ("tenure", "Tenure-based weighting - probability proportional to length of employment"),
}

WEIGHT_LABELS = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


class RuleConfigurator:
    """Collects, orders and confirms the prize configuration."""

    def __init__(self):
        self._prizes: list[dict] = []
        self.confirmed = False

    @property
    def prizes(self) -> list[dict]:
        """Prize dicts in draw order (keys: name, quantity, weight_rule, allow_duplicate, order)."""
        return [dict(prize) for prize in self._prizes]

    def total_prizes(self) -> int:
        return len(self._prizes)

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "order": len(self._prizes) + 1,
        }
        self._prizes.append(prize)
        return dict(prize)

    def move_prize(self, from_pos: int, to_pos: int) -> None:
        """Move a prize from one 1-based position to another."""
        count = len(self._prizes)
        if not (1 <= from_pos <= count and 1 <= to_pos <= count):
            raise ValueError(f"Positions must be between 1 and {count}.")
        prize = self._prizes.pop(from_pos - 1)
        self._prizes.insert(to_pos - 1, prize)
        self._renumber()

    def _renumber(self) -> None:
        for index, prize in enumerate(self._prizes, start=1):
            prize["order"] = index

    def has_repeat_winner_risk(self) -> bool:
        """Repeated winners are possible when several prizes exist and any allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def format_list(self) -> str:
        if not self._prizes:
            return "(no prizes configured)"
        lines = []
        for prize in self._prizes:
            lines.append(
                f"  {prize['order']}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
        return "\n".join(lines)

    def format_summary(self) -> str:
        risk = self.has_repeat_winner_risk()
        lines = [
            "",
            "=== Lottery Rule Summary ===",
            self.format_list(),
            f"Total number of prizes: {len(self._prizes)}",
            f"Repeated winner risk: {'YES' if risk else 'no'}",
        ]
        if risk:
            lines.append(
                "WARNING: The same person may win more than one prize, "
                "because at least one prize allows repeated wins."
            )
        return "\n".join(lines)

    # ------------------------------------------------------------ interactive
    def configure(self) -> bool:
        """Interactively configure prizes. Returns True when the user confirms the draw."""
        self._prizes = []
        self.confirmed = False

        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        print("  Uniform weighting: every employee has an equal chance.")
        print("  Points-based weighting: probability is inversely proportional to participation points.")
        print("  Tenure-based weighting: probability is proportional to length of employment.")
        print(f"You can configure up to {MAX_PRIZES} prizes.")

        while len(self._prizes) < MAX_PRIZES:
            print(f"\n--- Prize {len(self._prizes) + 1} ---")
            name = self._ask_unique_name()
            quantity = prompt_int("Number of items: ", minimum=1)
            weight_rule = self._ask_weight_rule()
            allow_duplicate = prompt_yes_no("Allow repeated wins for this prize? (y/n): ")
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            if len(self._prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not prompt_yes_no("Add another prize? (y/n): "):
                break

        if not self._prizes:
            print("No prizes configured.")
            return False

        if prompt_yes_no("Adjust prize order? (y/n): "):
            self._adjust_order()

        print(self.format_summary())
        if prompt_yes_no("Confirm and start the draw? (y/n): "):
            self.confirmed = True
        return self.confirmed

    def _ask_unique_name(self) -> str:
        while True:
            name = prompt("Prize name: ")
            if not name:
                print("Prize name must not be empty.")
                continue
            if any(prize["name"] == name for prize in self._prizes):
                print("Prize name must be unique.")
                continue
            return name

    def _ask_weight_rule(self) -> str:
        print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = prompt("Choose weight rule (1-3): ")
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice][0]
            print("Please enter 1, 2 or 3.")

    def _adjust_order(self) -> None:
        while True:
            print(self.format_list())
            raw = prompt("Move a prize: enter 'from to' positions (blank to finish): ")
            if not raw:
                return
            parts = raw.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Invalid input. Example: 2 1")
                continue
            try:
                self.move_prize(int(parts[0]), int(parts[1]))
            except ValueError as exc:
                print(exc)
