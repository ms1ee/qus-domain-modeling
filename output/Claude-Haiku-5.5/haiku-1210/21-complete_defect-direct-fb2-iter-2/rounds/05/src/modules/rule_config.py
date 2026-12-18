"""Interactive lottery rule configuration."""


class RuleConfigurator:
    """Collects prize configurations from the user."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self, input_func=None):
        self._input = input_func or input
        self.prizes = []

    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes")

    # ------------------------------------------------------------------
    # Main configuration loop
    # ------------------------------------------------------------------
    def configure(self):
        """Run the configuration dialog.

        Returns the confirmed list of prize dicts, or None if cancelled.
        """
        self.prizes = []
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("4. Review rules and confirm")
            print("0. Cancel and return")
            choice = self._ask("Select an option: ")

            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "4":
                if not self.prizes:
                    print("No prizes configured yet.")
                    continue
                self.print_summary()
                if self._confirm("Confirm and start the draw? (y/n): "):
                    return [dict(prize) for prize in self.prizes]
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------
    # Editing operations
    # ------------------------------------------------------------------
    def add_prize(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
            return

        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        if any(prize["name"] == name for prize in self.prizes):
            print(f"Prize name '{name}' already exists. Names must be unique.")
            return

        quantity_text = self._ask("Number of items (positive integer): ")
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            print("Number of items must be a positive integer.")
            return
        quantity = int(quantity_text)

        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance for everyone)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        rule = self.RULE_OPTIONS.get(self._ask("Select rule (1-3): "))
        if rule is None:
            print("Invalid weight rule selection.")
            return

        allow_duplicate = self._confirm("Allow repeated wins for this prize? (y/n): ")

        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        print(f"Prize '{name}' added.")

    def remove_prize(self):
        if not self.prizes:
            print("No prizes to remove.")
            return
        self._print_prize_list()
        text = self._ask("Enter the number of the prize to remove: ")
        if not text.isdigit() or not (1 <= int(text) <= len(self.prizes)):
            print("Invalid prize number.")
            return
        removed = self.prizes.pop(int(text) - 1)
        print(f"Prize '{removed['name']}' removed.")

    def reorder_prizes(self):
        if len(self.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self._print_prize_list()
        text = self._ask("Enter 'from to' positions (e.g. '2 1' to move prize 2 to position 1): ")
        parts = text.split()
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            print("Invalid input format.")
            return
        src, dst = int(parts[0]), int(parts[1])
        if not (1 <= src <= len(self.prizes) and 1 <= dst <= len(self.prizes)):
            print("Position out of range.")
            return
        prize = self.prizes.pop(src - 1)
        self.prizes.insert(dst - 1, prize)
        print("Prize order updated.")

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def _print_prize_list(self):
        print("Current prize order:")
        for idx, prize in enumerate(self.prizes, start=1):
            print(f"  {idx}. {prize['name']}")

    def has_repeat_risk(self):
        """Repeated winners are possible if any non-final prize allows repeats."""
        return any(prize["allow_duplicate"] for prize in self.prizes[:-1])

    def print_summary(self):
        print("\n--- Rule Summary ---")
        print(f"Total number of prizes: {len(self.prizes)}")
        for idx, prize in enumerate(self.prizes, start=1):
            dup = "Yes" if prize["allow_duplicate"] else "No"
            print(
                f"  {idx}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {self.RULE_LABELS[prize['weight_rule']]} | "
                f"Repeated wins allowed: {dup}"
            )
        if self.has_repeat_risk():
            print(
                "WARNING: Repeated winners may occur. Winners of prizes that allow "
                "repeated wins remain in the candidate pool for subsequent prizes."
            )
