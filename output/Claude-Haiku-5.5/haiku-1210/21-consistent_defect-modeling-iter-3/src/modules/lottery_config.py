"""Lottery rule configuration: prizes, weighting rules and rule summary."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}
WEIGHT_RULE_LABELS = {rule: label for rule, label in WEIGHT_RULE_OPTIONS.values()}


class LotteryConfigurator:
    """Collects prize configuration and produces the rule summary."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_repeat):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError("Prize name must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Invalid weight rule.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_repeat),
        }
        self.prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("Invalid prize number.")
        return self.prizes.pop(index)

    def move_prize(self, from_index, to_index):
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise ValueError("Invalid prize number.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def total_prizes(self):
        return len(self.prizes)

    def has_repeat_risk(self):
        """A repeat winner is possible when a later prize allows repeated wins."""
        return any(prize["allow_duplicate"] for index, prize in enumerate(self.prizes) if index > 0)

    def to_engine_prizes(self):
        return [dict(prize) for prize in self.prizes]

    def build_summary(self):
        lines = ["--- Rule Summary (draw order from top to bottom) ---"]
        for position, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{position}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total prizes: {self.total_prizes()} / {MAX_PRIZES}")
        if self.has_repeat_risk():
            lines.append("WARNING: Risk of repeated winners. Some employees may win more than one prize.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    def interactive_configure(self, input_func=input):
        """Interactive configuration loop. Returns True if the user confirms the draw."""
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show rule summary")
            print("5. Confirm and start draw")
            print("0. Cancel")
            choice = input_func("Select an option: ").strip()
            try:
                if choice == "1":
                    self._interactive_add(input_func)
                elif choice == "2":
                    self._interactive_remove(input_func)
                elif choice == "3":
                    self._interactive_reorder(input_func)
                elif choice == "4":
                    print(self.build_summary())
                elif choice == "5":
                    if not self.prizes:
                        print("Please add at least one prize.")
                        continue
                    print(self.build_summary())
                    answer = input_func("Confirm the rules and start the draw? (y/n): ").strip().lower()
                    if answer in ("y", "yes"):
                        self.confirmed = True
                        return True
                elif choice == "0":
                    return False
                else:
                    print("Invalid option.")
            except ValueError as exc:
                print(f"Error: {exc}")

    def _interactive_add(self, input_func):
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        name = input_func("Prize name (must be unique): ").strip()
        quantity_text = input_func("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            raise ValueError("Number of items must be a positive integer.")
        print("Weight rule:")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        rule_choice = input_func("Select weight rule (1/2/3): ").strip()
        if rule_choice not in WEIGHT_RULE_OPTIONS:
            raise ValueError("Invalid weight rule.")
        allow_text = input_func("Allow repeated wins? (y/n): ").strip().lower()
        if allow_text not in ("y", "yes", "n", "no"):
            raise ValueError("Please answer y or n.")
        self.add_prize(name, quantity, WEIGHT_RULE_OPTIONS[rule_choice][0], allow_text in ("y", "yes"))
        print("Prize added.")

    def _interactive_remove(self, input_func):
        if not self.prizes:
            raise ValueError("There are no prizes to remove.")
        print(self.build_summary())
        number = self._parse_number(input_func("Prize number to remove: "))
        removed = self.remove_prize(number - 1)
        print(f"Removed prize: {removed['name']}")

    def _interactive_reorder(self, input_func):
        if len(self.prizes) < 2:
            raise ValueError("At least two prizes are required to change the order.")
        print(self.build_summary())
        source = self._parse_number(input_func("Prize number to move: "))
        target = self._parse_number(input_func("New position: "))
        self.move_prize(source - 1, target - 1)
        print("Prize order updated.")

    @staticmethod
    def _parse_number(text):
        try:
            return int(str(text).strip())
        except ValueError:
            raise ValueError("Please enter a valid number.")
