"""Lottery rule configuration (prizes, weight rules, repeat-win settings)."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (equal chance for everyone)",
    "score": "Points-based weighting (probability inversely proportional to points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

WEIGHT_RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfigurator:
    """Collects and validates the prize configuration of a draw."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    # ---------------------------------------------------------- programmatic
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize index.")
        return self.prizes.pop(index)

    def move_prize(self, from_index, to_index):
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("Invalid prize index.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def set_order(self, order):
        """order: list of 1-based positions, e.g. [2, 1, 3]."""
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("Order must be a permutation of all prize numbers.")
        self.prizes = [self.prizes[i - 1] for i in order]

    def get_prizes(self):
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self):
        """Repeated winners are possible when more than one prize exists and a prize allows repeats."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def build_summary(self):
        lines = ["=== Lottery Rule Summary ===", "Prizes (in draw order):"]
        for idx, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {idx}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(f"Risk of repeated winners: {'Yes' if self.has_repeat_risk() else 'No'}")
        return "\n".join(lines)

    # ------------------------------------------------------------ interactive
    def configure_interactively(self, input_func=input, output_func=print):
        """Run the interactive configuration. Returns True if the user confirmed the draw."""
        self.prizes = []
        self.confirmed = False
        output_func("=== Lottery Rule Configuration ===")
        output_func("Weight rules: 1) Uniform  2) Points-based  3) Tenure-based")

        while len(self.prizes) < MAX_PRIZES:
            if self.prizes and not self._ask_yes_no(
                "Add another prize? (y/n): ", input_func, output_func
            ):
                break
            name = self._ask_prize_name(input_func, output_func)
            quantity = self._ask_positive_int("Number of items: ", input_func, output_func)
            weight_rule = self._ask_weight_rule(input_func, output_func)
            allow_duplicate = self._ask_yes_no(
                "Allow repeated wins for this prize? (y/n): ", input_func, output_func
            )
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            output_func(f"Prize added: {name}")

        if len(self.prizes) > 1 and self._ask_yes_no(
            "Adjust prize order? (y/n): ", input_func, output_func
        ):
            self._ask_order(input_func, output_func)

        output_func(self.build_summary())
        if self.has_repeat_risk():
            output_func("WARNING: Some employees may win more than one prize.")

        self.confirmed = self._ask_yes_no(
            "Confirm and start the draw? (y/n): ", input_func, output_func
        )
        return self.confirmed

    def _ask_prize_name(self, input_func, output_func):
        while True:
            name = input_func("Prize name: ").strip()
            if not name:
                output_func("Prize name cannot be empty.")
            elif any(p["name"] == name for p in self.prizes):
                output_func("Prize name must be unique.")
            else:
                return name

    def _ask_positive_int(self, prompt, input_func, output_func):
        while True:
            text = input_func(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            output_func("Please enter a positive integer.")

    def _ask_weight_rule(self, input_func, output_func):
        while True:
            choice = input_func("Weight rule (1/2/3): ").strip()
            if choice in WEIGHT_RULE_MENU:
                return WEIGHT_RULE_MENU[choice]
            output_func("Please choose 1, 2 or 3.")

    def _ask_yes_no(self, prompt, input_func, output_func):
        while True:
            answer = input_func(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            output_func("Please answer y or n.")

    def _ask_order(self, input_func, output_func):
        while True:
            text = input_func(
                f"Enter new order as numbers 1-{len(self.prizes)} separated by spaces "
                "(empty to keep current order): "
            ).strip()
            if not text:
                return
            try:
                order = [int(x) for x in text.split()]
                self.set_order(order)
                output_func("Prize order updated.")
                return
            except ValueError:
                output_func("Invalid order. Each prize number must appear exactly once.")
