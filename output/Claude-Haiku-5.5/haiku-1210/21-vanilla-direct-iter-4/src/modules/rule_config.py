"""Lottery rule configuration: prizes, weighting rules, summary and confirmation."""


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfigurator:
    """Holds and configures the list of prizes."""

    MAX_PRIZES = 5
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }
    WEIGHT_CHOICES = {
        "1": "equal",
        "2": "score",
        "3": "tenure",
    }

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        if len(self._prizes) >= self.MAX_PRIZES:
            raise RuleConfigError(f"Maximum of {self.MAX_PRIZES} prizes reached.")
        name = str(name).strip()
        if not name:
            raise RuleConfigError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("Quantity must be a positive integer.")
        if weight_rule not in self.WEIGHT_LABELS:
            raise RuleConfigError("Weight rule must be 'equal', 'score' or 'tenure'.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("Invalid prize index.")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise RuleConfigError("Invalid prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible when repeats are allowed and there are several prizes."""
        return len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes)

    def get_rule_summary(self):
        lines = ["", "=== Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"{'Order':<7}{'Prize':<18}{'Quantity':<10}{'Weight rule':<26}{'Repeat allowed'}")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index:<7}{prize['name']:<18}{prize['quantity']:<10}"
                f"{self.WEIGHT_LABELS[prize['weight_rule']]:<26}"
                f"{'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append("Weight rule explanation:")
        lines.append("  Uniform: every employee has an equal chance.")
        lines.append("  Points: probability proportional to participation points.")
        lines.append("  Tenure: probability proportional to length of employment (individual value / total value).")
        return "\n".join(lines)

    def interactive_configure(self, employee_count=None, input_func=input):
        """Interactively configure prizes. Returns True if the user confirms the rules."""
        self._prizes = []
        print("\n=== Lottery Rule Configuration ===")
        while len(self._prizes) < self.MAX_PRIZES:
            print(f"\n-- Prize #{len(self._prizes) + 1} --")
            name = self._ask_prize_name(input_func)
            quantity = self._ask_quantity(employee_count, input_func)
            rule = self._ask_weight_rule(input_func)
            allow = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ", input_func)
            self.add_prize(name, quantity, rule, allow)
            if len(self._prizes) >= self.MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): ", input_func):
                break

        if not self._prizes:
            print("No prizes configured.")
            return False

        if self._ask_yes_no("Adjust prize order? (y/n): ", input_func):
            self._adjust_order(input_func)

        print(self.get_rule_summary())
        if self.has_repeat_risk():
            print(
                "WARNING: Repeated winners are possible. Because some prizes allow repeated wins, "
                "a person may win more than one prize."
            )
        return self._ask_yes_no("Confirm rules and start the draw? (y/n): ", input_func)

    def _ask_prize_name(self, input_func):
        while True:
            name = input_func("Prize name: ").strip()
            if not name:
                print("Prize name must not be empty.")
                continue
            if any(prize["name"] == name for prize in self._prizes):
                print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _ask_quantity(self, employee_count, input_func):
        while True:
            text = input_func("Number of items (positive integer): ").strip()
            if not text.isdigit() or int(text) <= 0:
                print("Please enter a positive integer.")
                continue
            quantity = int(text)
            if employee_count is not None and quantity > employee_count:
                print(f"Quantity cannot exceed the number of employees ({employee_count}).")
                continue
            return quantity

    def _ask_weight_rule(self, input_func):
        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        while True:
            choice = input_func("Select 1/2/3: ").strip()
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice]
            print("Invalid choice, please select 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt, input_func):
        while True:
            answer = input_func(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _adjust_order(self, input_func):
        while True:
            print("\nCurrent prize order:")
            for index, prize in enumerate(self._prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = input_func("Enter 'from to' to move a prize (e.g. 3 1), or press Enter to finish: ").strip()
            if not text:
                return
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Invalid input. Use two numbers, e.g. '3 1'.")
                continue
            try:
                self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except RuleConfigError as exc:
                print(exc)
