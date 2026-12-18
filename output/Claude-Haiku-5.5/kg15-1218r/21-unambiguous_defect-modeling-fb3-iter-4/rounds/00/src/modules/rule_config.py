"""Lottery rule configuration: prizes, weighting rules, summary and confirmation."""


class RuleConfigurator:
    MAX_PRIZES = 5
    WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self, input_func=None, output_func=None):
        self._input = input_func or input
        self._print = output_func or print

    # ------------------------------------------------------------ main flow
    def configure(self):
        """Interactively configure prizes. Returns prize dicts, or None if cancelled."""
        prizes = []
        self._print(f"\n=== Lottery Rule Configuration (maximum {self.MAX_PRIZES} prizes) ===")
        while True:
            prizes.append(self._read_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                self._print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        self.print_summary(prizes)
        if self._ask_yes_no("Adjust the draw order? (y/n): "):
            self._adjust_order(prizes)
            self.print_summary(prizes)

        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            return None
        return prizes

    # ---------------------------------------------------------- prize input
    def _read_prize(self, existing):
        name = self._ask_prize_name(existing)
        quantity = self._ask_positive_int("Number of items for this prize: ")
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_prize_name(self, existing):
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing_names:
                self._print("Prize name must be unique.")
            else:
                return name

    def _ask_positive_int(self, prompt):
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

    def _ask_weight_rule(self):
        self._print("Weight calculation rule:")
        self._print("  1) Uniform weighting (equal chance for everyone)")
        self._print("  2) Points-based weighting (proportional to participation points)")
        self._print("  3) Tenure-based weighting (proportional to length of employment)")
        while True:
            choice = self._input("Select rule (1/2/3): ").strip()
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice]
            self._print("Invalid choice. Please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")

    # ---------------------------------------------------------- order/summary
    def _adjust_order(self, prizes):
        count = len(prizes)
        if count < 2:
            self._print("Only one prize; order unchanged.")
            return
        while True:
            text = self._input(
                f"Enter new order as prize numbers separated by spaces (e.g. "
                f"{' '.join(str(i) for i in range(count, 0, -1))}), or blank to keep: "
            ).strip()
            if not text:
                return
            try:
                order = [int(part) for part in text.split()]
            except ValueError:
                self._print("Invalid input. Use prize numbers only.")
                continue
            if sorted(order) != list(range(1, count + 1)):
                self._print(f"Order must contain each number from 1 to {count} exactly once.")
                continue
            reordered = [prizes[i - 1] for i in order]
            prizes[:] = reordered
            return

    def has_repeat_risk(self, prizes):
        return any(prize["allow_duplicate"] for prize in prizes)

    def print_summary(self, prizes):
        self._print("\n=== Rule Summary ===")
        if not prizes:
            self._print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            label = self.WEIGHT_LABELS[prize["weight_rule"]]
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            self._print(f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                        f"weighting: {label} | repeated wins: {repeat}")
        self._print(f"Total number of prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            self._print("WARNING: Repeated winners are possible under this configuration.")
        else:
            self._print("No risk of repeated winners under this configuration.")
