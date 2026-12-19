"""Interactive lottery rule configuration."""

MAX_PRIZES = 5
WEIGHT_RULE_CHOICES = {
    "1": ("equal", "Uniform weighting - every employee has an equal chance"),
    "2": ("score", "Points-based weighting - probability proportional to participation points"),
    "3": ("tenure", "Tenure-based weighting - probability proportional to length of employment"),
}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


class RuleConfigurator:
    """Collects prize configuration from the user and confirms it."""

    def __init__(self, employee_count):
        self.employee_count = employee_count
        self.prizes = []

    def configure(self):
        """
        Interactively configure prizes. Returns the confirmed list of prize dicts,
        or None if the user cancels.
        """
        self.prizes = []
        self._print_intro()
        while len(self.prizes) < MAX_PRIZES:
            print(f"\n--- Prize {len(self.prizes) + 1} (maximum {MAX_PRIZES}) ---")
            name = self._ask_unique_name()
            if name is None:
                break
            quantity = self._ask_positive_int("Number of items: ")
            rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no(
                "Allow repeated wins (winners may win later prizes)? (y/n): "
            )
            self.prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_duplicate,
            })

        if not self.prizes:
            print("No prizes configured.")
            return None
        if len(self.prizes) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
        return self._review()

    # ------------------------------------------------------------------ #
    def _print_intro(self):
        print("\n--- Lottery Rule Configuration ---")
        print("Weighting rules:")
        for key in sorted(WEIGHT_RULE_CHOICES):
            print(f"  {key}. {WEIGHT_RULE_CHOICES[key][1]}")
        print("  Individual weight = individual metric value / total metric value.")
        print(f"Employees available: {self.employee_count}")

    def _ask_unique_name(self):
        existing = {p["name"].lower() for p in self.prizes}
        while True:
            hint = " (press Enter to finish)" if self.prizes else ""
            name = input(f"Prize name{hint}: ").strip()
            if not name:
                if self.prizes:
                    return None
                print("At least one prize is required.")
                continue
            if name.lower() in existing:
                print(f"Prize name '{name}' already exists. Names must be unique.")
                continue
            return name

    @staticmethod
    def _ask_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    @staticmethod
    def _ask_weight_rule():
        print("Weight calculation rule:")
        for key in sorted(WEIGHT_RULE_CHOICES):
            print(f"  {key}. {WEIGHT_RULE_CHOICES[key][1]}")
        while True:
            choice = input("Choose 1/2/3: ").strip()
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice][0]
            print("Invalid choice, please enter 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    # ------------------------------------------------------------------ #
    def _print_summary(self):
        print("\n--- Rule Summary ---")
        rows = []
        for index, prize in enumerate(self.prizes, start=1):
            rows.append((
                index,
                prize["name"],
                prize["quantity"],
                WEIGHT_RULE_LABELS[prize["weight_rule"]],
                "Yes" if prize["allow_duplicate"] else "No",
            ))
        from utils.formatting import format_table
        print(format_table(["Order", "Prize", "Items", "Weighting", "Repeat allowed"], rows))
        total_items = sum(p["quantity"] for p in self.prizes)
        print(f"Total number of prizes: {len(self.prizes)}")
        print(f"Total number of items:  {total_items}")

        risky = [
            p["name"] for index, p in enumerate(self.prizes)
            if p["allow_duplicate"] and index < len(self.prizes) - 1
        ]
        if risky:
            print(
                "WARNING: Risk of repeated winners - winners of "
                + ", ".join(f"'{name}'" for name in risky)
                + " may also win subsequent prizes."
            )
        if total_items > self.employee_count:
            print(
                f"WARNING: total items ({total_items}) exceed the number of employees "
                f"({self.employee_count}); some prizes may be terminated."
            )

    def _review(self):
        while True:
            self._print_summary()
            choice = input(
                "Enter 'c' to confirm and start the draw, 'o' to change prize order, "
                "'a' to cancel: "
            ).strip().lower()
            if choice == "c":
                return [dict(p) for p in self.prizes]
            if choice == "o":
                self._reorder()
            elif choice == "a":
                print("Lottery configuration cancelled.")
                return None
            else:
                print("Invalid choice.")

    def _reorder(self):
        count = len(self.prizes)
        if count < 2:
            print("Only one prize; nothing to reorder.")
            return
        text = input(f"Enter new order as numbers 1-{count} separated by commas (e.g. 2,1): ").strip()
        try:
            order = [int(part.strip()) for part in text.split(",")]
        except ValueError:
            print("Invalid input.")
            return
        if sorted(order) != list(range(1, count + 1)):
            print(f"Order must contain each number from 1 to {count} exactly once.")
            return
        self.prizes = [self.prizes[i - 1] for i in order]
        print("Prize order updated.")
