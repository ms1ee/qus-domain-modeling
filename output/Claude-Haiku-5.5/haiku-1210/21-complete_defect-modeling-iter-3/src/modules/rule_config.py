"""Lottery rule configuration: prize setup, ordering, summary and confirmation."""

from modules.lottery_engine import LotteryEngine


class RuleConfigurator:
    """Interactive configurator for up to five prizes."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
        "2": ("score", "Points-based weighting (probability proportional to participation points)"),
        "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
    }

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func
        self._prizes = []

    # ----- public API -----

    def configure(self):
        """Run the interactive configuration. Returns True if the user confirms the draw."""
        self._prizes = []
        self._output("\n=== Lottery Rule Configuration ===")
        self._print_weight_explanation()

        self._add_prize_interactive()
        while len(self._prizes) < self.MAX_PRIZES and self._ask_yes_no("Add another prize? (y/n): "):
            self._add_prize_interactive()

        if len(self._prizes) > 1 and self._ask_yes_no("Adjust prize order? (y/n): "):
            self._adjust_order_interactive()

        self._output(self.summary_text())
        if self.has_repeat_risk():
            self._output(
                "WARNING: Repeated winners are possible. A prize allows repeated wins while "
                "multiple prizes are configured, so one employee may win more than once."
            )

        if self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            return True
        self._output("Draw cancelled. The configured rules were discarded.")
        self._prizes = []
        return False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize programmatically after validation."""
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        self._validate_name(name)
        self._validate_quantity(quantity)
        if weight_rule not in LotteryEngine.WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, index, up):
        """Move the prize at zero-based index up or down by one position."""
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Prize number out of range.")
        target = index - 1 if up else index + 1
        if target < 0 or target >= len(self._prizes):
            raise ValueError("Prize cannot be moved further in that direction.")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]

    def get_prizes(self):
        return [dict(prize) for prize in self._prizes]

    def has_repeat_risk(self):
        return LotteryEngine.detect_repeat_risk(self._prizes)

    def summary_text(self):
        lines = ["\n=== Rule Summary ==="]
        for index, prize in enumerate(self._prizes, start=1):
            rule_label = self._rule_label(prize["weight_rule"])
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {rule_label} | repeated wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Risk of repeated winners: {'YES' if self.has_repeat_risk() else 'NO'}")
        return "\n".join(lines)

    # ----- interactive helpers -----

    def _print_weight_explanation(self):
        self._output("Weighting rules:")
        self._output("  Each individual weight = individual metric value / total metric value.")
        for key, (_, label) in self.WEIGHT_OPTIONS.items():
            self._output(f"  {key}) {label}")

    def _add_prize_interactive(self):
        name = self._prompt_valid("Prize name (must be unique): ", self._parse_name)
        quantity = self._prompt_valid("Number of items (positive integer): ", self._parse_quantity)
        weight_rule = self._prompt_valid(
            "Weight rule (1 = uniform, 2 = points, 3 = tenure): ", self._parse_weight_rule
        )
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        self._output(f"Prize '{name}' added.")

    def _adjust_order_interactive(self):
        while True:
            self._output("Current prize order:")
            for index, prize in enumerate(self._prizes, start=1):
                self._output(f"  {index}. {prize['name']}")
            text = self._ask("Enter '<number> up' or '<number> down' to move a prize, Enter to finish: ")
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not parts[0].isdigit() or parts[1].lower() not in ("up", "down"):
                self._output("Invalid input. Example: '2 up'.")
                continue
            try:
                self.move_prize(int(parts[0]) - 1, parts[1].lower() == "up")
            except ValueError as exc:
                self._output(str(exc))

    def _prompt_valid(self, prompt, parser):
        while True:
            text = self._ask(prompt)
            try:
                return parser(text)
            except ValueError as exc:
                self._output(str(exc))

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._output("Please answer 'y' or 'n'.")

    def _ask(self, prompt):
        return self._input(prompt).strip()

    # ----- validation -----

    def _parse_name(self, text):
        self._validate_name(text)
        return text

    def _validate_name(self, name):
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists. Please choose another name.")

    def _parse_quantity(self, text):
        try:
            value = int(text)
        except ValueError:
            raise ValueError("Number of items must be a positive integer.")
        self._validate_quantity(value)
        return value

    @staticmethod
    def _validate_quantity(value):
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError("Number of items must be a positive integer.")

    def _parse_weight_rule(self, text):
        if text not in self.WEIGHT_OPTIONS:
            raise ValueError("Please choose 1, 2 or 3.")
        return self.WEIGHT_OPTIONS[text][0]

    def _rule_label(self, rule):
        for key, (value, label) in self.WEIGHT_OPTIONS.items():
            if value == rule:
                return label.split(" (")[0]
        return rule
