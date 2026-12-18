"""Interactive lottery rule configuration."""


WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}

WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_CHOICES.values()}


class LotteryConfigurator:
    """Collects prize configuration from the user and returns prize dicts.

    Each returned prize dict has keys: "name", "quantity", "weight_rule"
    ("equal" | "score" | "tenure"), "allow_duplicate" (bool). The list order is the draw order.
    """

    MAX_PRIZES = 5

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    def configure(self):
        """Run the configuration dialog. Returns the list of prizes, or None if cancelled."""
        self.prizes = []
        self._print("\n--- Lottery Rule Configuration ---")
        self._print("Up to {} prizes can be configured.".format(self.MAX_PRIZES))

        while len(self.prizes) < self.MAX_PRIZES:
            self.prizes.append(self._read_prize(len(self.prizes) + 1))
            if len(self.prizes) >= self.MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        self._reorder_prizes()
        self._print_summary()

        if not self._ask_yes_no("Confirm the configuration and start the draw? (y/n): "):
            self._print("Draw cancelled.")
            return None
        return [dict(prize) for prize in self.prizes]

    # ----------------------------------------------------------- prize input
    def _read_prize(self, index):
        self._print("\n-- Prize {} --".format(index))
        name = self._read_unique_name()
        quantity = self._read_positive_int("Number of items: ")
        rule = self._read_weight_rule()
        self._print("Repeated wins: if allowed, winners of earlier prizes may win this prize again.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _read_unique_name(self):
        existing = {prize["name"] for prize in self.prizes}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing:
                self._print("Prize name '{}' already exists. Please choose a unique name.".format(name))
            else:
                return name

    def _read_positive_int(self, prompt):
        while True:
            text = self._input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                self._print("Please enter a positive integer.")
                continue
            if value <= 0:
                self._print("Please enter a positive integer.")
                continue
            return value

    def _read_weight_rule(self):
        self._print("Weight calculation rules:")
        for key, (_, label) in WEIGHT_CHOICES.items():
            self._print("  {}. {}".format(key, label))
        while True:
            choice = self._input("Select weight rule (1-3): ").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice][0]
            self._print("Invalid choice, please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer 'y' or 'n'.")

    # ------------------------------------------------------------- ordering
    def _reorder_prizes(self):
        while True:
            self._print("\nCurrent draw order:")
            self._print_prize_list()
            text = self._input(
                "Adjust order: 'u N' move prize N up, 'd N' move prize N down, "
                "Enter to continue: ").strip().lower()
            if not text:
                return
            parts = text.split()
            if len(parts) != 2 or parts[0] not in ("u", "d") or not parts[1].isdigit():
                self._print("Invalid command.")
                continue
            position = int(parts[1]) - 1
            if not 0 <= position < len(self.prizes):
                self._print("Prize number out of range.")
                continue
            target = position - 1 if parts[0] == "u" else position + 1
            if not 0 <= target < len(self.prizes):
                self._print("Cannot move the prize any further in that direction.")
                continue
            self.prizes[position], self.prizes[target] = self.prizes[target], self.prizes[position]

    # -------------------------------------------------------------- summary
    def _print_prize_list(self):
        for order, prize in enumerate(self.prizes, start=1):
            self._print("  {}. {} | items: {} | weighting: {} | repeat wins: {}".format(
                order, prize["name"], prize["quantity"],
                WEIGHT_LABELS[prize["weight_rule"]],
                "allowed" if prize["allow_duplicate"] else "not allowed"))

    def has_repeat_risk(self):
        total_items = sum(prize["quantity"] for prize in self.prizes)
        return total_items > 1 and any(prize["allow_duplicate"] for prize in self.prizes)

    def _print_summary(self):
        total_items = sum(prize["quantity"] for prize in self.prizes)
        self._print("\n--- Rule Summary ---")
        self._print_prize_list()
        self._print("Total number of prizes: {}".format(len(self.prizes)))
        self._print("Total number of items: {}".format(total_items))
        if self.has_repeat_risk():
            self._print("WARNING: There is a risk of repeated winners. "
                        "Some prizes allow winners of earlier prizes to win again.")
        else:
            self._print("No risk of repeated winners detected.")
