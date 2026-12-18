MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_EXPLANATION = [
    "Weight calculation rules:",
    "  1. Uniform weighting: every employee has an equal chance.",
    "  2. Points-based weighting: probability is inversely proportional to participation points.",
    "  3. Tenure-based weighting: probability is proportional to length of employment.",
    "     (individual weight = individual metric value / total metric value)",
]

WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_OPTIONS.values()}


class RuleConfigurator:
    """Interactively configures prizes and confirms the lottery rules."""

    def __init__(self, input_func=None, output_func=None):
        self._input = input_func or input
        self._print = output_func or print

    # ------------------------------------------------------------------ #
    # Main flow
    # ------------------------------------------------------------------ #
    def configure(self, employees):
        """Return the confirmed list of prize dicts, or None if cancelled."""
        if not employees:
            self._print("No employees loaded. Cannot configure prizes.")
            return None

        for line in WEIGHT_EXPLANATION:
            self._print(line)

        prizes = []
        while True:
            prizes.append(self._ask_prize(prizes, len(employees)))
            if len(prizes) >= MAX_PRIZES:
                self._print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self.yes_no("Add another prize?"):
                break

        if len(prizes) > 1 and self.yes_no("Adjust prize draw order?"):
            prizes = self._reorder(prizes)

        for line in self.summary_lines(prizes):
            self._print(line)

        if not self.yes_no("Confirm the rules and start the draw?"):
            self._print("Draw cancelled.")
            return None
        return prizes

    # ------------------------------------------------------------------ #
    # Prize input
    # ------------------------------------------------------------------ #
    def _ask_prize(self, existing, employee_count):
        existing_names = {prize["name"] for prize in existing}
        self._print(f"\nConfiguring prize {len(existing) + 1} of up to {MAX_PRIZES}:")

        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing_names:
                self._print("Prize name must be unique.")
            else:
                break

        while True:
            text = self._input("Number of items: ").strip()
            try:
                quantity = int(text)
            except ValueError:
                self._print("Please enter a positive integer.")
                continue
            if quantity <= 0:
                self._print("Number of items must be a positive integer.")
            elif quantity > employee_count:
                self._print(f"Number of items cannot exceed the number of employees ({employee_count}).")
            else:
                break

        self._print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_OPTIONS.items():
            self._print(f"  {key}. {label}")
        while True:
            choice = self._input("Choose 1, 2 or 3: ").strip()
            if choice in WEIGHT_OPTIONS:
                weight_rule = WEIGHT_OPTIONS[choice][0]
                break
            self._print("Invalid choice, please enter 1, 2 or 3.")

        allow_duplicate = self.yes_no(
            "Allow repeated wins (employees who already won an earlier prize may win again)?"
        )

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        while True:
            self._print("Current draw order:")
            for idx, prize in enumerate(prizes, 1):
                self._print(f"  {idx}. {prize['name']}")
            text = self._input("Enter the new order as numbers separated by commas (e.g. 2,1,3): ").strip()
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._print("Invalid input.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._print("The order must include every prize number exactly once.")
                continue
            return [prizes[i - 1] for i in order]

    # ------------------------------------------------------------------ #
    # Summary
    # ------------------------------------------------------------------ #
    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible when a later prize allows duplicates."""
        return any(prize["allow_duplicate"] for prize in prizes[1:])

    def summary_lines(self, prizes):
        lines = ["", "=== Rule Summary ==="]
        for idx, prize in enumerate(prizes, 1):
            lines.append(
                f"  {idx}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            lines.append(
                "WARNING: Repeated winners are possible. Employees who won an earlier prize "
                "may win again in a later prize."
            )
        else:
            lines.append("No risk of repeated winners.")
        return lines

    # ------------------------------------------------------------------ #
    # Input helpers
    # ------------------------------------------------------------------ #
    def yes_no(self, prompt):
        while True:
            answer = self._input(f"{prompt} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")
