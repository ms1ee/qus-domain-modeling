"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (equal chance for everyone)",
    "score": "Points-based weighting (inversely proportional to participation points)",
    "tenure": "Tenure-based weighting (proportional to length of employment)",
}

WEIGHT_RULE_SHORT = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}

CONFIG_MENU_TEXT = """
 Lottery Rule Configuration
 1. Add prize
 2. Adjust prize order
 3. Remove prize
 4. Show rule summary
 5. Confirm rules and proceed to draw
 0. Cancel
"""


class LotteryConfiguration:
    """Collects and validates the prize rules."""

    def __init__(self):
        self.max_prizes = MAX_PRIZES
        self.confirmed = False
        self.repeat_winner_risk_warning = False
        self.prizes = []

    # ------------------------------------------------------------------ #
    # Main configuration loop
    # ------------------------------------------------------------------ #
    def configure(self):
        """Run the configuration dialog. Returns the confirmed prize list or None."""
        self.confirmed = False
        while True:
            print(CONFIG_MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.reorder_prizes()
            elif choice == "3":
                self.remove_prize()
            elif choice == "4":
                self.show_summary()
            elif choice == "5":
                if not self.prizes:
                    print("Please add at least one prize before confirming.")
                    continue
                self.show_summary()
                if self._ask_yes_no("Confirm the rule configuration and start the draw? (y/n): "):
                    self.confirmed = True
                    return [dict(prize) for prize in self.prizes]
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Prize management
    # ------------------------------------------------------------------ #
    def add_prize(self):
        if len(self.prizes) >= self.max_prizes:
            print(f"Maximum of {self.max_prizes} prizes reached.")
            return

        name = self._ask_unique_name()
        quantity = self._ask_positive_int("Number of items (positive integer): ")

        print("Weight calculation rule:")
        for key, rule in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        weight_rule = None
        while weight_rule is None:
            choice = input("Select weight rule (1-3): ").strip()
            weight_rule = WEIGHT_RULE_CHOICES.get(choice)
            if weight_rule is None:
                print("Invalid choice, please select 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
                "draw_order": len(self.prizes) + 1,
            }
        )
        self._refresh()
        print(f"Prize '{name}' added.")

    def reorder_prizes(self):
        if len(self.prizes) < 2:
            print("At least two prizes are needed to adjust the order.")
            return
        self.show_prize_list()
        source = self._ask_index("Enter the position of the prize to move: ")
        if source is None:
            return
        target = self._ask_index("Enter the new position: ")
        if target is None:
            return
        prize = self.prizes.pop(source)
        self.prizes.insert(target, prize)
        self._refresh()
        print("Prize order updated.")

    def remove_prize(self):
        if not self.prizes:
            print("No prizes to remove.")
            return
        self.show_prize_list()
        index = self._ask_index("Enter the position of the prize to remove: ")
        if index is None:
            return
        removed = self.prizes.pop(index)
        self._refresh()
        print(f"Prize '{removed['name']}' removed.")

    # ------------------------------------------------------------------ #
    # Display
    # ------------------------------------------------------------------ #
    def show_prize_list(self):
        print(f"{'Pos':<5}{'Name':<20}{'Items':<8}{'Weight rule':<16}{'Repeat allowed'}")
        for index, prize in enumerate(self.prizes, start=1):
            print(
                f"{index:<5}{prize['name']:<20}{prize['quantity']:<8}"
                f"{WEIGHT_RULE_SHORT[prize['weight_rule']]:<16}"
                f"{'Yes' if prize['allow_duplicate'] else 'No'}"
            )

    def show_summary(self):
        print("\n--- Rule Summary ---")
        if not self.prizes:
            print("No prizes configured.")
            print()
            return
        self.show_prize_list()
        total_items = sum(prize["quantity"] for prize in self.prizes)
        print(f"\nTotal number of prizes: {len(self.prizes)} (maximum {self.max_prizes})")
        print(f"Total number of items: {total_items}")
        if self.repeat_winner_risk_warning:
            print(
                "WARNING: There is a risk of repeated winners. Some prizes allow "
                "employees who already won to win again."
            )
        else:
            print("No risk of repeated winners.")
        print()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _refresh(self):
        for index, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = index
        self.repeat_winner_risk_warning = (
            len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes)
        )

    def _ask_unique_name(self):
        existing = {prize["name"] for prize in self.prizes}
        while True:
            name = input("Prize name (must be unique): ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in existing:
                print(f"A prize named '{name}' already exists.")
            else:
                return name

    def _ask_positive_int(self, prompt):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("Please enter a positive integer.")

    def _ask_index(self, prompt):
        text = input(prompt).strip()
        if not text.isdigit() or not (1 <= int(text) <= len(self.prizes)):
            print("Invalid position.")
            return None
        return int(text) - 1

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
