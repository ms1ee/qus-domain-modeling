"""Interactive configuration of lottery prizes and rules."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Collects prize definitions from the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    def configure(self, employee_count=None):
        """Run the configuration dialog.

        Returns the list of prize dicts if the user confirms, otherwise None.
        """
        self.prizes = []
        self._print("\n==== Lottery Rule Configuration ====")
        self._print(f"You can configure up to {MAX_PRIZES} prizes.")
        self._print("Weighting rules:")
        self._print("  1. Uniform weighting: every employee has an equal chance.")
        self._print("  2. Points-based weighting: probability proportional to participation points.")
        self._print("  3. Tenure-based weighting: probability proportional to length of employment.")
        self._print("  Individual weight = individual metric value / total metric value.")

        self._collect_prizes()
        self._adjust_order()
        self._show_summary(employee_count)

        if self._ask_yes_no("Confirm and start the draw? (y/n): "):
            return [dict(prize) for prize in self.prizes]
        self._print("Configuration cancelled.")
        return None

    # ----------------------------------------------------------- prize entry
    def _collect_prizes(self):
        while True:
            self.prizes.append(self._read_prize())
            if len(self.prizes) >= MAX_PRIZES:
                self._print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

    def _read_prize(self):
        self._print(f"\n-- Prize {len(self.prizes) + 1} --")
        name = self._read_name()
        quantity = self._read_quantity()
        rule = self._read_rule()
        allow_duplicate = self._ask_yes_no(
            "Allow winners of this prize to win again in later prizes? (y/n): "
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _read_name(self):
        existing = {p["name"] for p in self.prizes}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if name in existing:
                self._print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _read_quantity(self):
        while True:
            raw = self._input("Number of items (positive integer): ").strip()
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a positive integer.")
                continue
            if value <= 0:
                self._print("Please enter a positive integer.")
                continue
            return value

    def _read_rule(self):
        self._print("Weight calculation rule:")
        self._print("  1. Uniform weighting")
        self._print("  2. Points-based weighting")
        self._print("  3. Tenure-based weighting")
        while True:
            choice = self._input("Choose 1/2/3: ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice]
            self._print("Invalid choice. Please enter 1, 2 or 3.")

    # -------------------------------------------------------------- ordering
    def _show_order(self):
        self._print("Current draw order:")
        for idx, prize in enumerate(self.prizes, 1):
            self._print(f"  {idx}. {prize['name']} (x{prize['quantity']})")

    def _adjust_order(self):
        if len(self.prizes) < 2:
            return
        self._show_order()
        count = len(self.prizes)
        while True:
            raw = self._input(
                "Enter new draw order as numbers separated by commas (e.g. 2,1), "
                "or press Enter to keep: "
            ).strip()
            if not raw:
                return
            try:
                order = [int(part.strip()) for part in raw.split(",")]
            except ValueError:
                self._print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, count + 1)):
                self._print(f"Please use each number from 1 to {count} exactly once.")
                continue
            self.prizes = [self.prizes[i - 1] for i in order]
            self._show_order()
            return

    # --------------------------------------------------------------- summary
    def _show_summary(self, employee_count):
        total_items = sum(p["quantity"] for p in self.prizes)
        self._print("\n==== Rule Summary ====")
        self._print(f"Total number of prizes: {len(self.prizes)}")
        for idx, prize in enumerate(self.prizes, 1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            self._print(
                f"  {idx}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {repeat}"
            )
        self._print(f"Total prize items: {total_items}")
        if any(p["allow_duplicate"] for p in self.prizes[:-1]):
            self._print(
                "WARNING: Risk of repeated winners. A winner of a prize that allows "
                "repeats may be drawn again in later prizes."
            )
        if employee_count is not None and total_items > employee_count:
            self._print(
                "WARNING: Total prize items exceed the number of employees. "
                "Some draws may be terminated."
            )

    # ---------------------------------------------------------------- helpers
    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")
