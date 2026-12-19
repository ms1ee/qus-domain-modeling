"""Lottery rule configuration: prizes, weighting rules and confirmation."""

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
MAX_PRIZES = 5


class LotteryRuleConfigurator:
    """Collects and validates prize configuration from the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []
        self.confirmed = False

    # ----------------------------------------------------------- programmatic
    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        """Add a prize after validating every field. Returns the prize dict."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Prize name must not be empty.")
        name = name.strip()
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name already exists: {name}")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def has_repeat_winner_risk(self) -> bool:
        """A repeated winner is possible when there are several prizes and
        at least one prize allows repeated wins."""
        return len(self.prizes) >= 2 and any(
            prize["allow_duplicate"] for prize in self.prizes
        )

    def build_summary(self) -> str:
        """Return the rule summary text (prize list, total, repeat-winner risk)."""
        lines = [
            "=== Lottery Rule Summary ===",
            f"Total prizes: {len(self.prizes)}",
        ]
        for position, prize in enumerate(self.prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{position}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible. A person may win more than "
                "one prize because some prizes allow repeated wins."
            )
        return "\n".join(lines)

    # -------------------------------------------------------- interactive flow
    def configure_interactively(self) -> list:
        """Ask the user for up to MAX_PRIZES prizes and an optional reordering."""
        self._print(f"\n=== Lottery Rule Configuration (maximum {MAX_PRIZES} prizes) ===")
        while len(self.prizes) < MAX_PRIZES:
            self._print(f"\nPrize {len(self.prizes) + 1}:")
            name = self._ask("Prize name (must be unique): ", self._parse_unique_name)
            quantity = self._ask("Number of items (positive integer): ",
                                 self._parse_positive_int)
            weight_rule = self._ask(
                "Weight rule - 1) Uniform  2) Points-based  3) Tenure-based: ",
                self._parse_weight_choice,
            )
            allow_duplicate = self._ask("Allow repeated wins? (y/n): ",
                                        self._parse_yes_no)
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            if len(self.prizes) >= MAX_PRIZES:
                self._print("Maximum number of prizes reached.")
                break
            if not self._ask("Add another prize? (y/n): ", self._parse_yes_no):
                break
        if len(self.prizes) > 1 and self._ask(
                "Adjust prize order? (y/n): ", self._parse_yes_no):
            self.reorder_interactively()
        return list(self.prizes)

    def reorder_interactively(self) -> None:
        """Ask for a new prize order given as a permutation such as 2,1,3."""
        self._print("Current prize order:")
        for position, prize in enumerate(self.prizes, start=1):
            self._print(f"  {position}. {prize['name']}")
        new_order = self._ask(
            "Enter the new order as numbers separated by commas (e.g. 2,1,3): ",
            self._parse_order,
        )
        self.prizes = [self.prizes[index] for index in new_order]
        self.confirmed = False

    def confirm_interactively(self) -> bool:
        """Show the rule summary and ask for confirmation to start the draw."""
        self._print(self.build_summary())
        answer = self._ask("Confirm and start the draw? (y/n): ", self._parse_yes_no)
        self.confirmed = answer
        return answer

    # ---------------------------------------------------------------- parsers
    def _ask(self, prompt, parser):
        while True:
            raw = self._input(prompt)
            try:
                return parser(raw.strip())
            except ValueError as exc:
                self._print(f"Invalid input: {exc}")

    def _parse_unique_name(self, raw: str) -> str:
        if not raw:
            raise ValueError("prize name must not be empty.")
        if any(prize["name"] == raw for prize in self.prizes):
            raise ValueError(f"prize name '{raw}' already exists.")
        return raw

    @staticmethod
    def _parse_positive_int(raw: str) -> int:
        try:
            value = int(raw)
        except ValueError:
            raise ValueError("please enter a positive integer.")
        if value <= 0:
            raise ValueError("please enter a positive integer.")
        return value

    @staticmethod
    def _parse_weight_choice(raw: str) -> str:
        if raw not in WEIGHT_CHOICES:
            raise ValueError("please enter 1, 2 or 3.")
        return WEIGHT_CHOICES[raw]

    @staticmethod
    def _parse_yes_no(raw: str) -> bool:
        lowered = raw.lower()
        if lowered in ("y", "yes"):
            return True
        if lowered in ("n", "no"):
            return False
        raise ValueError("please enter y or n.")

    def _parse_order(self, raw: str) -> list:
        try:
            indices = [int(part.strip()) - 1 for part in raw.split(",")]
        except ValueError:
            raise ValueError("please enter numbers separated by commas.")
        if sorted(indices) != list(range(len(self.prizes))):
            raise ValueError(f"each number from 1 to {len(self.prizes)} must appear once.")
        return indices
