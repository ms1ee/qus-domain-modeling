"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "uniform weighting"),
    "2": ("score", "points-based weighting"),
    "3": ("tenure", "tenure-based weighting"),
}


class RuleConfigurator:
    """Collects prize configuration from the user and returns prize dicts."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._output("Please enter y or n.")

    def _ask_prize_name(self, existing_names):
        while True:
            name = self._ask("Prize name: ")
            if not name:
                self._output("Prize name cannot be empty.")
            elif name in existing_names:
                self._output("Prize name must be unique. '{}' already exists.".format(name))
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items (positive integer): ")
            try:
                value = int(text)
            except ValueError:
                self._output("Please enter a valid integer.")
                continue
            if value <= 0:
                self._output("Number of items must be a positive integer.")
                continue
            return value

    def _ask_weight_rule(self):
        self._output("Weight calculation rule:")
        self._output("  1. Uniform weighting (every employee has an equal chance)")
        self._output("  2. Points-based weighting (probability proportional to participation points)")
        self._output("  3. Tenure-based weighting (probability proportional to length of employment)")
        while True:
            choice = self._ask("Choose 1/2/3: ")
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice][0]
            self._output("Invalid choice.")

    def _ask_prize(self, existing_names):
        name = self._ask_prize_name(existing_names)
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_order(self, prizes):
        while True:
            text = self._ask("Enter the new order as numbers separated by commas (e.g. 2,1,3): ")
            try:
                positions = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._output("Invalid input.")
                continue
            if sorted(positions) != list(range(1, len(prizes) + 1)):
                self._output("You must list every prize number exactly once.")
                continue
            return [prizes[position - 1] for position in positions]

    def _show_summary(self, prizes, employee_count):
        self._output("")
        self._output("=== Rule Summary ===")
        for index, prize in enumerate(prizes, start=1):
            weight_text = dict(WEIGHT_RULE_OPTIONS.values())
            weight_label = {
                "equal": "uniform weighting",
                "score": "points-based weighting",
                "tenure": "tenure-based weighting",
            }[prize["weight_rule"]]
            self._output("{}. {} | items: {} | {} | repeat wins: {}".format(
                index, prize["name"], prize["quantity"], weight_label,
                "allowed" if prize["allow_duplicate"] else "not allowed"))
        self._output("Total number of prizes: {}".format(len(prizes)))
        total_items = sum(prize["quantity"] for prize in prizes)
        if total_items > employee_count:
            self._output("Warning: total items ({}) exceed the number of employees ({}); "
                         "some prizes may be terminated.".format(total_items, employee_count))
        if any(prize["allow_duplicate"] for prize in prizes):
            self._output("Warning: repeated winners are possible; the same employee may win more than one prize.")

    def configure(self, employee_count):
        """Run the configuration dialog. Returns a list of prize dicts, or None if the user cancels."""
        self._output("=== Lottery Rule Configuration ===")
        prizes = []
        while True:
            prizes.append(self._ask_prize([prize["name"] for prize in prizes]))
            if len(prizes) >= MAX_PRIZES:
                self._output("Maximum of {} prizes reached.".format(MAX_PRIZES))
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        if len(prizes) > 1 and self._ask_yes_no("Adjust prize order? (y/n): "):
            prizes = self._ask_order(prizes)

        self._show_summary(prizes, employee_count)
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            return None
        return prizes
