"""Lottery rule configuration: prizes, weighting rules, summary and confirmation."""

MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
REPEAT_RISK_WARNING = (
    "WARNING: Some prizes allow repeated wins. The same employee may win more than one prize."
)


class LotteryRule:
    def __init__(self):
        self.prizes = []
        self.confirmed = False

    # ----- configuration -----
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError(f"Invalid weight rule: {weight_rule}")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def reorder(self, new_order):
        """new_order: 1-based prize numbers in the desired order."""
        n = len(self.prizes)
        if sorted(new_order) != list(range(1, n + 1)):
            raise ValueError(f"Order must be a permutation of 1..{n}.")
        self.prizes = [self.prizes[i - 1] for i in new_order]

    def total_prizes(self):
        return len(self.prizes)

    def total_quantity(self):
        return sum(p["quantity"] for p in self.prizes)

    def has_repeat_risk(self):
        return any(p["allow_duplicate"] for p in self.prizes)

    def to_engine_prizes(self):
        return [dict(p) for p in self.prizes]

    def summary_text(self):
        lines = ["=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {self.total_prizes()}")
        lines.append(f"Total number of winners: {self.total_quantity()}")
        lines.append(f"Risk of repeated winners: {'YES' if self.has_repeat_risk() else 'NO'}")
        if self.has_repeat_risk():
            lines.append(REPEAT_RISK_WARNING)
        return "\n".join(lines)

    # ----- interactive configuration -----
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter 'y' or 'n'.")

    def _ask_prize_name(self):
        while True:
            name = self._ask("Prize name (must be unique): ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print(f"Prize name '{name}' already exists.")
                continue
            return name

    def _ask_quantity(self, headcount):
        while True:
            text = self._ask("Number of items (positive integer): ")
            try:
                quantity = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if quantity <= 0:
                print("Number of items must be positive.")
                continue
            if headcount is not None and quantity > headcount:
                print(f"Number of items cannot exceed the number of employees ({headcount}).")
                continue
            return quantity

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        print("  (Uniform: equal chance; Points: probability proportional to participation points;")
        print("   Tenure: probability proportional to length of employment.)")
        while True:
            choice = self._ask("Select weight rule (1/2/3): ")
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice][0]
            print("Invalid choice.")

    def _add_prize_interactively(self, headcount):
        print(f"\n--- Prize {len(self.prizes) + 1} ---")
        name = self._ask_prize_name()
        quantity = self._ask_quantity(headcount)
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        self.add_prize(name, quantity, weight_rule, allow_duplicate)
        print(f"Prize '{name}' added.")

    def _adjust_order_interactively(self):
        print(self.summary_text())
        n = len(self.prizes)
        while True:
            text = self._ask(
                f"Enter the new order as prize numbers separated by spaces (1-{n}): "
            )
            try:
                order = [int(x) for x in text.split()]
                self.reorder(order)
                print("Prize order updated.")
                return
            except ValueError:
                print(f"Invalid order. Use each number from 1 to {n} exactly once.")

    def configure_interactively(self, headcount=None):
        """Interactive configuration. Returns True if the user confirmed the rules."""
        print("\n=== Lottery Rule Configuration ===")
        print(f"You can add up to {MAX_PRIZES} prizes.")
        while True:
            self._add_prize_interactively(headcount)
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        if len(self.prizes) > 1 and self._ask_yes_no("Adjust prize order? (y/n): "):
            self._adjust_order_interactively()

        print()
        print(self.summary_text())
        self.confirmed = self._ask_yes_no("Confirm the rules and start the draw? (y/n): ")
        return self.confirmed
