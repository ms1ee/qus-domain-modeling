"""Interactive lottery rule configuration."""


class RuleConfigurator:
    """Collects prize definitions from the user and confirms them."""

    MAX_PRIZES = 5
    WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting (equal chance for everyone)",
        "score": "Points-based weighting (probability inversely proportional to points)",
        "tenure": "Tenure-based weighting (probability proportional to employment months)",
    }
    SHORT_LABELS = {"equal": "uniform", "score": "points", "tenure": "tenure"}

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self._prizes: list[dict] = []

    @property
    def prizes(self) -> list[dict]:
        return [dict(p) for p in self._prizes]

    def configure(self) -> list[dict]:
        """Run the interactive prize configuration and return the prize list."""
        self._prizes = []
        self._print(f"Configure prizes (maximum {self.MAX_PRIZES}).")
        while len(self._prizes) < self.MAX_PRIZES:
            self._prizes.append(self._ask_prize())
            if len(self._prizes) >= self.MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break
        self._adjust_order()
        return self.prizes

    def _ask_prize(self) -> dict:
        self._print(f"\n--- Prize {len(self._prizes) + 1} ---")
        name = self._ask_name()
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no(
            "Allow repeated wins (people who already won a prize may win this one)?",
            default=False,
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_name(self) -> str:
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self._prizes):
                self._print("Prize name must be unique.")
                continue
            return name

    def _ask_quantity(self) -> int:
        while True:
            raw = self._input("Number of items: ").strip()
            try:
                quantity = int(raw)
                if quantity > 0:
                    return quantity
            except ValueError:
                pass
            self._print("Please enter a positive integer.")

    def _ask_weight_rule(self) -> str:
        self._print("Weight calculation rule:")
        for key, rule in self.WEIGHT_CHOICES.items():
            self._print(f"  {key}. {self.WEIGHT_LABELS[rule]}")
        while True:
            choice = self._input("Select rule (1-3): ").strip()
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice]
            self._print("Invalid choice, please select 1, 2 or 3.")

    def _ask_yes_no(self, question: str, default: bool = False) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            answer = self._input(f"{question} {hint}: ").strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")

    def _adjust_order(self) -> None:
        if len(self._prizes) < 2:
            return
        if not self._ask_yes_no("Adjust the prize draw order?", default=False):
            return
        while True:
            self._print("Current draw order:")
            for index, prize in enumerate(self._prizes, start=1):
                self._print(f"  {index}. {prize['name']}")
            raw = self._input("Enter new order as numbers separated by commas: ").strip()
            try:
                order = [int(x.strip()) for x in raw.split(",")]
            except ValueError:
                self._print("Invalid input, please enter numbers.")
                continue
            if sorted(order) != list(range(1, len(self._prizes) + 1)):
                self._print("The order must contain each prize number exactly once.")
                continue
            self._prizes = [self._prizes[i - 1] for i in order]
            return

    def has_repeat_risk(self) -> bool:
        """True if any prize allows repeated winners."""
        return any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self) -> list[str]:
        lines = ["Rule summary:"]
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {self.SHORT_LABELS[prize['weight_rule']]} | "
                f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append("WARNING: Repeated winners are possible for some prizes.")
        return lines

    def show_summary_and_confirm(self) -> bool:
        """Display the rule summary and ask the user to confirm the draw."""
        for line in self.summary_lines():
            self._print(line)
        return self._ask_yes_no("Confirm and start the draw?", default=False)
