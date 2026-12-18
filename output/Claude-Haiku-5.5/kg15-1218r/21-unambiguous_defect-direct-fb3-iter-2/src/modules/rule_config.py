"""Lottery rule configuration: prizes, weight rules, order and confirmation."""


WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "every employee has an equal chance",
    "score": "probability proportional to participation points",
    "tenure": "probability proportional to length of employment",
}
MAX_PRIZES = 5


class RuleConfigurator:
    """Collects and validates lottery prize configuration."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    def reset(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be one of: equal, score, tenure.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def move_prize(self, from_index, to_index):
        """Move a prize (0-based indices) to a new position."""
        count = len(self._prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("Prize index out of range.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def set_order(self, order):
        """Reorder prizes; order is a list of 0-based indices covering every prize once."""
        if sorted(order) != list(range(len(self._prizes))):
            raise ValueError("Order must contain each prize number exactly once.")
        self._prizes = [self._prizes[i] for i in order]

    def repeat_warnings(self, num_employees):
        """Return a list of warning messages about possible repeated winners."""
        warnings = []
        repeat_names = [p["name"] for p in self._prizes if p["allow_duplicate"]]
        if repeat_names and len(self._prizes) > 1:
            warnings.append(
                "Risk of repeated winners: repeated wins are allowed for "
                + ", ".join(f"'{n}'" for n in repeat_names)
                + ", so the same employee may win more than one prize."
            )
        total_items = sum(p["quantity"] for p in self._prizes)
        if total_items > num_employees:
            warnings.append(
                f"Total items ({total_items}) exceed the number of employees ({num_employees}); "
                "some prizes may be terminated for lack of candidates."
            )
        return warnings

    def rule_summary(self, num_employees):
        lines = ["", "=== Rule Summary ===", f"Total number of prizes: {len(self._prizes)}"]
        headers = ("#", "Prize", "Items", "Weight rule", "Repeat allowed")
        rows = []
        for index, prize in enumerate(self._prizes, start=1):
            rows.append(
                (
                    str(index),
                    prize["name"],
                    str(prize["quantity"]),
                    WEIGHT_RULE_LABELS[prize["weight_rule"]],
                    "Yes" if prize["allow_duplicate"] else "No",
                )
            )
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        lines.append("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
        for row in rows:
            lines.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
        lines.append("")
        for warning in self.repeat_warnings(num_employees):
            lines.append(f"WARNING: {warning}")
        if self._prizes:
            lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Interactive configuration
    # ------------------------------------------------------------------ #
    def interactive_configure(self, num_employees):
        """Ask the user to configure prizes. Returns the prize list if confirmed, else None."""
        self.reset()
        print("\n=== Lottery Rule Configuration ===")
        print(f"You can add up to {MAX_PRIZES} prizes.")
        print("Weight rules:")
        for key, rule in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}) {WEIGHT_RULE_LABELS[rule]}: {WEIGHT_RULE_DESCRIPTIONS[rule]}")

        while len(self._prizes) < MAX_PRIZES:
            print(f"\n--- Prize #{len(self._prizes) + 1} ---")
            name = self._ask_prize_name()
            quantity = self._ask_quantity()
            rule = self._ask_weight_rule()
            allow = self._ask_yes_no("Allow repeated wins for this prize? (y/n) [n]: ", default=False)
            self.add_prize(name, quantity, rule, allow)
            if len(self._prizes) >= MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize? (y/n) [n]: ", default=False):
                break

        if not self._prizes:
            print("No prizes configured.")
            return None

        if len(self._prizes) > 1:
            self._ask_order()

        print(self.rule_summary(num_employees))

        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return None
        return self.prizes

    def _ask_prize_name(self):
        while True:
            name = input("Prize name (must be unique): ").strip()
            if not name:
                print("Prize name must not be empty.")
                continue
            if any(p["name"] == name for p in self._prizes):
                print(f"Prize name '{name}' already exists. Please enter a different name.")
                continue
            return name

    @staticmethod
    def _ask_quantity():
        while True:
            text = input("Number of items (positive integer): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid positive integer.")
                continue
            if value <= 0:
                print("Number of items must be greater than 0.")
                continue
            return value

    @staticmethod
    def _ask_weight_rule():
        while True:
            choice = input("Weight rule (1: uniform, 2: points, 3: tenure): ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice]
            print("Please enter 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt, default=None):
        while True:
            answer = input(prompt).strip().lower()
            if not answer and default is not None:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _ask_order(self):
        while True:
            print("\nCurrent prize order:")
            for index, prize in enumerate(self._prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = input("Enter new order as numbers separated by commas (e.g. 2,1,3), or press Enter to keep: ").strip()
            if not text:
                return
            try:
                order = [int(part.strip()) - 1 for part in text.split(",")]
                self.set_order(order)
                return
            except ValueError:
                print("Invalid order. Each prize number must appear exactly once.")
