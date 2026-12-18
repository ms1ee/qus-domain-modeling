"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Collects prize definitions from the user and confirms them."""

    def __init__(self, input_func=None):
        self._input = input_func or input
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def configure(self):
        """
        Interactively configure prizes. Returns the confirmed prize list
        (engine format) or None if the user cancels or no prize is defined.
        """
        self._prizes = []
        print("=== Lottery Rule Configuration ===")
        print(f"You can add up to {MAX_PRIZES} prizes.")

        while len(self._prizes) < MAX_PRIZES:
            prize = self._ask_prize(len(self._prizes) + 1)
            self._prizes.append(prize)
            if len(self._prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break

        if not self._prizes:
            return None

        if len(self._prizes) > 1 and self._ask_yes_no("Adjust prize order?", default=False):
            self._reorder()

        print(self.summary_text())
        if self.has_repeat_risk():
            print("WARNING: Repeated winners are possible because some prizes allow repeat wins.")

        if self._ask_yes_no("Confirm the rules and start the draw?", default=True):
            return self.prizes
        print("Rule configuration cancelled.")
        return None

    def has_repeat_risk(self, prizes=None):
        prizes = self._prizes if prizes is None else prizes
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def summary_text(self):
        lines = ["=== Rule Summary ===", f"Total prizes: {len(self._prizes)}"]
        for i, prize in enumerate(self._prizes, start=1):
            repeat = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"  {i}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append(f"Repeated winner risk: {'Yes' if self.has_repeat_risk() else 'No'}")
        return "\n".join(lines)

    def _ask_prize(self, number):
        print(f"--- Prize {number} ---")
        existing = {p["name"] for p in self._prizes}

        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in existing:
                print("Prize name must be unique.")
            else:
                break

        while True:
            text = self._input("Number of items (positive integer): ").strip()
            try:
                quantity = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if quantity <= 0:
                print("Please enter a positive integer.")
                continue
            break

        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        while True:
            choice = self._input("Select weight rule [1-3]: ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice]
                break
            print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?", default=False)

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self):
        n = len(self._prizes)
        while True:
            print("Current order:")
            for i, prize in enumerate(self._prizes, start=1):
                print(f"  {i}. {prize['name']}")
            text = self._input(
                "Enter the new order as numbers separated by commas (e.g. 2,1): "
            ).strip()
            try:
                order = [int(x.strip()) for x in text.split(",")]
            except ValueError:
                print("Invalid input.")
                continue
            if sorted(order) != list(range(1, n + 1)):
                print("The order must contain each prize number exactly once.")
                continue
            self._prizes = [self._prizes[i - 1] for i in order]
            return

    def _ask_yes_no(self, question, default):
        hint = "Y/n" if default else "y/N"
        while True:
            answer = self._input(f"{question} [{hint}]: ").strip().lower()
            if answer == "":
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
