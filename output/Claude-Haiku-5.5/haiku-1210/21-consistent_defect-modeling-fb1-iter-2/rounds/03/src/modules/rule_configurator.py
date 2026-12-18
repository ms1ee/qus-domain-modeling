"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = [
    ("equal", "Uniform weighting",
     "Every employee has an equal chance."),
    ("score", "Points-based weighting",
     "Probability is inversely proportional to participation points."),
    ("tenure", "Tenure-based weighting",
     "Probability is proportional to length of employment "
     "(individual weight = individual value / total value)."),
]
WEIGHT_LABELS = {rule: label for rule, label, _ in WEIGHT_RULE_OPTIONS}


class RuleConfigurator:
    """Collects prize configurations from the user and builds rule summaries."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    # ------------------------------------------------------------------ #
    # Main flow
    # ------------------------------------------------------------------ #
    def configure(self):
        """Run the configuration dialog.

        Returns the list of prize dictionaries (keys: name, quantity,
        weight_rule, allow_duplicate, draw_order) once the user confirms,
        or None when the user cancels.
        """
        prizes = []
        self._print("=== Lottery Rule Configuration ===")
        while True:
            self._print(f"\nPrizes configured: {len(prizes)}/{MAX_PRIZES}")
            if len(prizes) >= MAX_PRIZES:
                self._print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add a prize? [y/n]: "):
                if prizes:
                    break
                self._print("At least one prize is required.")
                continue
            self._add_prize(prizes)

        if self._ask_yes_no("Adjust the prize drawing order? [y/n]: "):
            self.adjust_order(prizes)

        self._print("")
        self._print(self.build_summary(prizes))
        if not self._ask_yes_no("Confirm the rules and start the draw? [y/n]: "):
            self._print("Draw cancelled.")
            return None
        return prizes

    def _add_prize(self, prizes):
        name = self._ask_prize_name(prizes)
        quantity = self._ask_quantity()
        rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no(
            "Allow repeated wins for this prize? [y/n]: ")
        prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
            "draw_order": len(prizes) + 1,
        })
        self._print(f"Prize '{name}' added.")

    def _ask_prize_name(self, prizes):
        while True:
            name = self._ask("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in prizes):
                self._print("Prize name must be unique.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items (positive integer): ").strip()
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
        self._print("Weight calculation rules:")
        for index, (_, label, description) in enumerate(WEIGHT_RULE_OPTIONS, start=1):
            self._print(f"  {index}. {label}: {description}")
        while True:
            choice = self._ask("Choose weight rule [1-3]: ").strip()
            if choice in ("1", "2", "3"):
                return WEIGHT_RULE_OPTIONS[int(choice) - 1][0]
            self._print("Please enter 1, 2 or 3.")

    def adjust_order(self, prizes):
        """Let the user change the draw order of the prizes in place."""
        if not prizes:
            return
        while True:
            self._print("Current draw order:")
            for index, prize in enumerate(prizes, start=1):
                self._print(f"  {index}. {prize['name']}")
            text = self._ask(
                "Enter the new order as numbers separated by commas "
                "(empty to keep current order): ").strip()
            if not text:
                return
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._print("Invalid input. Please enter numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._print("Order must contain each prize number exactly once.")
                continue
            reordered = [prizes[i - 1] for i in order]
            prizes[:] = reordered
            for index, prize in enumerate(prizes, start=1):
                prize["draw_order"] = index
            self._print("Draw order updated.")
            return

    # ------------------------------------------------------------------ #
    # Summary helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible when any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in prizes)

    def build_summary(self, prizes):
        lines = ["=== Rule Summary ==="]
        for prize in prizes:
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{prize['draw_order']}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            lines.append("WARNING: There is a risk of repeated winners "
                         "because some prizes allow repeated wins.")
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Input helpers
    # ------------------------------------------------------------------ #
    def _ask(self, prompt):
        return self._input(prompt)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")
