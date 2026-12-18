"""Lottery rule configuration: prizes, ordering, risk warnings and confirmation."""

from modules.lottery_engine import MAX_PRIZES

RULE_CHOICES = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}


class RuleConfigurator:
    """Interactively configures prizes and returns a confirmed prize list."""

    def __init__(self, input_func=None):
        self._input = input_func or input
        self._prizes = []

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible when some prize allows repeats and there are several prizes."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def configure(self):
        """Configure prizes and confirm. Returns the prize list, or None if cancelled."""
        self._prizes = []
        print(f"Prize configuration (maximum {MAX_PRIZES} prizes)")
        while len(self._prizes) < MAX_PRIZES:
            self._prizes.append(self._ask_prize())
            if len(self._prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        while True:
            self.print_summary()
            choice = self._prompt(
                "Enter 'c' to confirm and start the draw, 'o' to change prize order, "
                "'x' to cancel: "
            ).lower()
            if choice == "c":
                return [dict(p) for p in self._prizes]
            if choice == "o":
                self._reorder()
            elif choice == "x":
                print("Lottery configuration cancelled.")
                return None
            else:
                print("Invalid option.")

    def print_summary(self):
        print("=" * 60)
        print("Rule Summary")
        print("=" * 60)
        for index, prize in enumerate(self._prizes, start=1):
            rule_text = {"equal": "uniform", "score": "points", "tenure": "tenure"}[prize["weight_rule"]]
            dup_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {rule_text} | repeated wins: {dup_text}"
            )
        print(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk(self._prizes):
            print("WARNING: Repeated winners are possible because repeated wins are allowed for some prizes.")
        else:
            print("No risk of repeated winners detected.")
        print("=" * 60)

    def _ask_prize(self):
        print("-" * 60)
        while True:
            name = self._prompt("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self._prizes):
                print("Prize name must be unique.")
                continue
            break

        while True:
            text = self._prompt("Number of items (positive integer): ")
            try:
                quantity = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if quantity <= 0:
                print("Number of items must be positive.")
                continue
            break

        print("Weight calculation rule:")
        for key, (_, description) in RULE_CHOICES.items():
            print(f"  {key}. {description}")
        while True:
            key = self._prompt("Choose 1/2/3: ")
            if key in RULE_CHOICES:
                weight_rule = RULE_CHOICES[key][0]
                break
            print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self):
        count = len(self._prizes)
        while True:
            text = self._prompt(f"Enter new order as numbers 1-{count} separated by commas: ")
            try:
                order = [int(x.strip()) for x in text.split(",")]
            except ValueError:
                print("Invalid input.")
                continue
            if sorted(order) != list(range(1, count + 1)):
                print("Order must contain each prize number exactly once.")
                continue
            self._prizes = [self._prizes[i - 1] for i in order]
            print("Prize order updated.")
            return

    def _ask_yes_no(self, message):
        while True:
            answer = self._prompt(message).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _prompt(self, message):
        return self._input(message).strip()
