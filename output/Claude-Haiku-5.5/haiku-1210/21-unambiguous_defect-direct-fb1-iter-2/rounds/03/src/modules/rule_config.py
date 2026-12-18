"""Interactive lottery rule configuration (prizes, weighting, duplicates)."""


class RuleConfigurator:
    """Collects prize configuration from the user and returns the final prize list."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting"),
        "2": ("score", "Points-based weighting"),
        "3": ("tenure", "Tenure-based weighting"),
    }

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """Run the configuration menu.

        Returns the list of prize dicts after the user confirms the draw,
        or None if the user cancels.
        """
        while True:
            print("\n----- Lottery Rule Configuration -----")
            print("  1. Add prize")
            print("  2. Remove prize")
            print("  3. Change prize order")
            print("  4. Review rule summary and confirm")
            print("  0. Cancel and return to main menu")
            choice = input("Select an option: ").strip()

            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.change_order()
            elif choice == "4":
                if not self.prizes:
                    print("No prizes configured yet. Please add at least one prize.")
                    continue
                self.show_summary()
                if self._confirm("Confirm the rules and start the draw? (y/n): "):
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Prize editing
    # ------------------------------------------------------------------ #
    def add_prize(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
            return

        name = self._ask_name()
        if name is None:
            print("Prize addition cancelled.")
            return
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._confirm(
            "Allow repeated wins for this prize? (y/n): "
        )

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"Prize '{name}' added.")

    def remove_prize(self):
        if not self.prizes:
            print("No prizes to remove.")
            return
        self._print_prize_list()
        index = self._ask_index("Enter the number of the prize to remove: ")
        if index is None:
            print("Removal cancelled.")
            return
        removed = self.prizes.pop(index)
        print(f"Prize '{removed['name']}' removed.")

    def change_order(self):
        if len(self.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self._print_prize_list()
        source = self._ask_index("Enter the number of the prize to move: ")
        if source is None:
            print("Order change cancelled.")
            return
        target = self._ask_index(
            f"Enter the new position (1-{len(self.prizes)}): "
        )
        if target is None:
            print("Order change cancelled.")
            return
        prize = self.prizes.pop(source)
        self.prizes.insert(target, prize)
        print("Prize order updated.")
        self._print_prize_list()

    # ------------------------------------------------------------------ #
    # Summary
    # ------------------------------------------------------------------ #
    def has_repeat_risk(self):
        """Repeated winners are possible if a prize allowing duplicates
        is followed by at least one later prize."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def show_summary(self):
        print("\n----- Rule Summary -----")
        self._print_prize_list()
        total_items = sum(p["quantity"] for p in self.prizes)
        print(f"Total number of prizes: {len(self.prizes)}")
        print(f"Total number of items: {total_items}")
        print("Drawing order follows the list above.")
        if self.has_repeat_risk():
            print(
                "WARNING: There is a risk of repeated winners. A prize allowing "
                "repeated wins is followed by another prize, so a winner may win again."
            )
        else:
            print("No risk of repeated winners under the current rules.")
        print("------------------------")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _print_prize_list(self):
        if not self.prizes:
            print("(No prizes configured)")
            return
        for index, prize in enumerate(self.prizes, start=1):
            rule_label = self._rule_label(prize["weight_rule"])
            dup_label = "Yes" if prize["allow_duplicate"] else "No"
            print(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {rule_label} | Repeated wins allowed: {dup_label}"
            )

    def _rule_label(self, rule):
        for _key, (value, label) in self.WEIGHT_OPTIONS.items():
            if value == rule:
                return label
        return rule

    def _ask_name(self):
        while True:
            name = input("Prize name (leave empty to cancel): ").strip()
            if not name:
                return None
            if any(p["name"] == name for p in self.prizes):
                print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = input("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("Please enter a positive integer.")

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        for key, (_value, label) in self.WEIGHT_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("Select a weight rule: ").strip()
            if choice in self.WEIGHT_OPTIONS:
                return self.WEIGHT_OPTIONS[choice][0]
            print("Invalid choice, please select 1, 2 or 3.")

    def _ask_index(self, prompt):
        text = input(prompt).strip()
        if not text.isdigit():
            print("Invalid number.")
            return None
        number = int(text)
        if number < 1 or number > len(self.prizes):
            print("Number out of range.")
            return None
        return number - 1

    @staticmethod
    def _confirm(prompt):
        answer = input(prompt).strip().lower()
        return answer in ("y", "yes")
