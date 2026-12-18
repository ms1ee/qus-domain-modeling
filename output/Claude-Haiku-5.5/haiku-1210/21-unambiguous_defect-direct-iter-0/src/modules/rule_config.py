"""Interactive lottery rule configuration."""


class RuleConfigurator:
    """Collects prize configuration from the user."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }
    YES_ANSWERS = ("y", "yes", "是", "s")

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    # ------------------------------------------------------------- main flow
    def run(self):
        """Run the configuration. Returns prize list, or None if cancelled."""
        self.prizes = []
        self._print("\n==== Lottery Rule Configuration ====")
        self._print("Weight rules:")
        self._print("  1. Uniform weighting: every employee has an equal chance")
        self._print("  2. Points-based weighting: probability proportional to participation points")
        self._print("  3. Tenure-based weighting: probability proportional to length of employment")
        self._print("  Individual weight = individual metric value / total metric value")

        while len(self.prizes) < self.MAX_PRIZES:
            if self.prizes and not self._yes("Add another prize? (y/n): "):
                break
            self.add_prize()

        if len(self.prizes) >= self.MAX_PRIZES:
            self._print(f"Maximum of {self.MAX_PRIZES} prizes reached.")

        while self._yes("Adjust the prize order? (y/n): "):
            self._reorder()

        self.show_summary()
        if not self._yes("Confirm the rules and start the draw? (y/n): "):
            self._print("Draw cancelled.")
            return None
        return [dict(p) for p in self.prizes]

    # ------------------------------------------------------------ prize entry
    def add_prize(self):
        name = self._ask_name()
        quantity = self._ask_quantity()
        rule = self._ask_rule()
        allow_duplicate = self._ask_allow_duplicate()
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self._print(f"Prize '{name}' added.")
        return prize

    def _ask_name(self):
        existing = {p["name"] for p in self.prizes}
        while True:
            name = self._ask("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing:
                self._print("Prize name must be unique.")
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._print("Please enter a positive integer.")

    def _ask_rule(self):
        self._print("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
        while True:
            choice = self._ask("Choose weight rule (1/2/3): ").strip()
            if choice in self.RULE_OPTIONS:
                return self.RULE_OPTIONS[choice]
            self._print("Invalid choice.")

    def _ask_allow_duplicate(self):
        return self._yes("Allow repeated wins for this prize? (y/n): ")

    # ----------------------------------------------------------- order & info
    def _reorder(self):
        self._show_prize_list()
        try:
            src = int(self._ask("Position of the prize to move: ").strip())
            dst = int(self._ask("New position: ").strip())
        except ValueError:
            self._print("Please enter valid numbers.")
            return
        n = len(self.prizes)
        if not (1 <= src <= n and 1 <= dst <= n):
            self._print("Positions out of range.")
            return
        item = self.prizes.pop(src - 1)
        self.prizes.insert(dst - 1, item)
        self._print("Prize order updated.")
        self._show_prize_list()

    def repeat_risk_prizes(self):
        """Prizes whose winners may appear again in later prizes."""
        risky = []
        for idx, prize in enumerate(self.prizes):
            if prize["allow_duplicate"] and idx < len(self.prizes) - 1:
                risky.append(prize["name"])
        return risky

    def has_repeat_risk(self):
        return bool(self.repeat_risk_prizes())

    def _show_prize_list(self):
        self._print("Current prize order:")
        for idx, p in enumerate(self.prizes, start=1):
            self._print(f"  {idx}. {p['name']} | quantity: {p['quantity']} | "
                        f"rule: {self.RULE_LABELS[p['weight_rule']]} | "
                        f"repeat allowed: {'yes' if p['allow_duplicate'] else 'no'}")

    def show_summary(self):
        self._print("\n==== Rule Summary ====")
        self._show_prize_list()
        self._print(f"Total number of prizes: {len(self.prizes)}")
        risky = self.repeat_risk_prizes()
        if risky:
            self._print("WARNING: Repeated winners are possible. Prizes allowing repeats "
                        f"and followed by other prizes: {', '.join(risky)}")
        else:
            self._print("No repeated-winner risk detected.")

    # ----------------------------------------------------------------- helpers
    def _ask(self, prompt):
        return self._input(prompt)

    def _yes(self, prompt):
        return self._ask(prompt).strip().lower() in self.YES_ANSWERS
