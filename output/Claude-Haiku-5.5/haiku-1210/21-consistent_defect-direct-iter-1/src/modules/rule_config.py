"""Lottery rule configuration: prizes, weight rules, summary and confirmation."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


def _ask_yes_no(input_func, prompt):
    while True:
        answer = input_func(prompt).strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


class RuleConfigurator:
    """Collects and validates prize configuration."""

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------------ #
    # Programmatic configuration
    # ------------------------------------------------------------------ #
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        if len(self.prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"At most {MAX_PRIZES} prizes can be configured.")
        if not isinstance(name, str) or not name.strip():
            raise RuleConfigError("Prize name cannot be empty.")
        name = name.strip()
        if any(p["name"] == name for p in self.prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return prize

    def reorder(self, new_order):
        """new_order: a permutation of 0-based indices of the current prize list."""
        if sorted(new_order) != list(range(len(self.prizes))):
            raise RuleConfigError("Invalid prize order.")
        self.prizes = [self.prizes[i] for i in new_order]

    def has_repeat_risk(self):
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def summary_text(self):
        lines = ["", "===== Rule Summary =====", "Prize list:"]
        for i, p in enumerate(self.prizes, start=1):
            lines.append(
                f"  {i}. {p['name']} | Quantity: {p['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"Repeat wins allowed: {'Yes' if p['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append("WARNING: Repeated winners are possible; a person may win more than one prize.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Interactive configuration
    # ------------------------------------------------------------------ #
    def interactive_configure(self, input_func=input, print_func=print):
        """Run the interactive configuration. Returns prize list, or None if cancelled."""
        self.prizes = []
        print_func("Lottery rule configuration (maximum %d prizes)." % MAX_PRIZES)
        print_func("Weighting rules:")
        print_func("  1) Uniform weighting: every employee has an equal chance.")
        print_func("  2) Points-based weighting: probability inversely proportional to participation points.")
        print_func("  3) Tenure-based weighting: probability proportional to length of employment.")
        while True:
            self._prompt_prize(input_func, print_func)
            if len(self.prizes) >= MAX_PRIZES:
                print_func("Maximum number of prizes reached.")
                break
            if not _ask_yes_no(input_func, "Add another prize? (y/n): "):
                break

        if not self.prizes:
            return None

        if len(self.prizes) > 1 and _ask_yes_no(input_func, "Adjust prize order? (y/n): "):
            self._prompt_reorder(input_func, print_func)

        print_func(self.summary_text())
        if not _ask_yes_no(input_func, "Confirm and start the draw? (y/n): "):
            self.prizes = []
            return None
        return [dict(p) for p in self.prizes]

    def _prompt_prize(self, input_func, print_func):
        name = self._ask_name(input_func, print_func)
        quantity = self._ask_quantity(input_func, print_func)
        weight_rule = self._ask_weight_rule(input_func, print_func)
        allow_duplicate = _ask_yes_no(
            input_func, "Allow previous winners to win this prize again? (y/n): "
        )
        self.add_prize(name, quantity, weight_rule, allow_duplicate)
        print_func(f"Prize '{name}' added.")

    def _ask_name(self, input_func, print_func):
        while True:
            name = input_func("Prize name: ").strip()
            if not name:
                print_func("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print_func("Prize name must be unique.")
                continue
            return name

    @staticmethod
    def _ask_quantity(input_func, print_func):
        while True:
            raw = input_func("Number of items (positive integer): ").strip()
            try:
                value = int(raw)
            except ValueError:
                print_func("Please enter a positive integer.")
                continue
            if value <= 0:
                print_func("Please enter a positive integer.")
                continue
            return value

    @staticmethod
    def _ask_weight_rule(input_func, print_func):
        print_func("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
        while True:
            choice = input_func("Select weight rule (1/2/3): ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice]
            print_func("Please enter 1, 2 or 3.")

    def _prompt_reorder(self, input_func, print_func):
        print_func("Current prize order:")
        for i, p in enumerate(self.prizes, start=1):
            print_func(f"  {i}. {p['name']}")
        while True:
            raw = input_func("Enter new order as numbers separated by commas (blank to keep): ").strip()
            if not raw:
                return
            try:
                order = [int(x.strip()) - 1 for x in raw.split(",")]
            except ValueError:
                print_func("Invalid input.")
                continue
            if sorted(order) != list(range(len(self.prizes))):
                print_func("Invalid order: each prize number must appear exactly once.")
                continue
            self.reorder(order)
            return
