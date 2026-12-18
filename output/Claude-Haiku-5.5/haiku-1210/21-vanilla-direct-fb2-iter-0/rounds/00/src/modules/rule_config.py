"""Interactive lottery rule configuration."""

MAX_PRIZES = 5


class RuleConfigurator:
    """Collects prize configuration from the user and confirms it."""

    WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    MAX_PRIZES = MAX_PRIZES

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self, employee_count):
        """Run the configuration dialog.

        Returns the list of prize dicts once confirmed, or None if cancelled.
        """
        self._output("\n=== Prize configuration (maximum 5 prizes) ===")
        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                self._output("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        prizes = self._adjust_order(prizes)
        self._print_summary(prizes, employee_count)

        if not self._ask_yes_no("Confirm the rules and start the draw?"):
            self._output("Draw cancelled.")
            return None
        return prizes

    def summary_lines(self, prizes, employee_count):
        lines = ["", "=== Rule summary ==="]
        for position, prize in enumerate(prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {position}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat}"
            )
        total_quantity = sum(p["quantity"] for p in prizes)
        lines.append(f"Total number of prizes: {len(prizes)}")
        lines.append(f"Total items to draw: {total_quantity}")

        risky = [p["name"] for p in prizes if p["allow_duplicate"]]
        if risky:
            lines.append(
                "WARNING: Risk of repeated winners. Winners of these prizes may be drawn again "
                f"in later prizes: {', '.join(risky)}"
            )
        else:
            lines.append("No risk of repeated winners.")

        if total_quantity > employee_count:
            lines.append(
                f"WARNING: Total prize quantity ({total_quantity}) exceeds employee count "
                f"({employee_count}); some prizes may be terminated."
            )
        return lines

    def _print_summary(self, prizes, employee_count):
        for line in self.summary_lines(prizes, employee_count):
            self._output(line)

    def _ask_prize(self, existing):
        existing_names = {p["name"] for p in existing}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._output("Prize name cannot be empty.")
            elif name in existing_names:
                self._output("Prize name must be unique.")
            else:
                break

        quantity = self._ask_positive_int("Number of items: ")

        self._output("Weight calculation rule:")
        self._output("  1) Uniform weighting (every employee has an equal chance)")
        self._output("  2) Points-based weighting (probability proportional to participation points)")
        self._output("  3) Tenure-based weighting (probability proportional to length of employment)")
        while True:
            choice = self._input("Select rule [1-3]: ").strip()
            if choice in self.WEIGHT_CHOICES:
                weight_rule = self.WEIGHT_CHOICES[choice]
                break
            self._output("Invalid choice, please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no(
            "Allow winners of this prize to remain in the pool for later prizes (repeated wins)?"
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            return prizes
        while True:
            self._output("Current prize order:")
            for position, prize in enumerate(prizes, start=1):
                self._output(f"  {position}. {prize['name']}")
            text = self._input(
                "Enter a new order as numbers separated by spaces (e.g. 2 1 3), or press Enter to keep: "
            ).strip()
            if not text:
                return prizes
            try:
                order = [int(token) for token in text.replace(",", " ").split()]
            except ValueError:
                self._output("Invalid input, please enter numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._output("The order must include each prize number exactly once.")
                continue
            return [prizes[i - 1] for i in order]

    def _ask_positive_int(self, prompt):
        while True:
            text = self._input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._output("Please enter a positive integer.")

    def _ask_yes_no(self, prompt):
        while True:
            text = self._input(f"{prompt} (y/n): ").strip().lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            self._output("Please answer y or n.")
