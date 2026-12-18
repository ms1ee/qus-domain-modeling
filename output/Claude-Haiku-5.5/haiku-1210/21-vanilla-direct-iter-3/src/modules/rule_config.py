"""Lottery rule configuration (prizes, weight rules, repeat rules)."""

MAX_PRIZES = 5

WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Interactive configuration of up to 5 prizes."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def configure(self):
        """Run the interactive configuration.

        Returns the confirmed list of prize dicts, or None if cancelled.
        Prize dict keys: name, quantity, weight_rule, allow_duplicate.
        """
        self._prizes = []
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Adjust prize order")
            print("3. Remove prize")
            print("4. Finish configuration")
            print("0. Cancel")
            choice = input("Select an option: ").strip()

            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._adjust_order()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                if not self._prizes:
                    print("At least one prize is required.")
                    continue
                print(self.summary_text())
                if self.has_repeat_risk():
                    print("WARNING: Some prizes allow repeated wins. The same employee may win more than once.")
                if self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
                    return self.prizes
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if len(self._prizes) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return

        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        if any(p["name"] == name for p in self._prizes):
            print("Prize name must be unique.")
            return

        quantity = self._ask_positive_int("Number of items (positive integer): ")

        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            choice = input("Select weight rule (1/2/3): ").strip()
            weight_rule = WEIGHT_OPTIONS.get(choice)
            if weight_rule is None:
                print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        print(f"Prize '{name}' added.")

    def _adjust_order(self):
        if len(self._prizes) < 2:
            print("At least two prizes are required to adjust order.")
            return
        self._print_prize_list()
        src = self._ask_index("Move prize at position: ", len(self._prizes))
        dst = self._ask_index("To position: ", len(self._prizes))
        prize = self._prizes.pop(src)
        self._prizes.insert(dst, prize)
        print("Prize order updated.")

    def _remove_prize(self):
        if not self._prizes:
            print("No prizes to remove.")
            return
        self._print_prize_list()
        idx = self._ask_index("Remove prize at position: ", len(self._prizes))
        removed = self._prizes.pop(idx)
        print(f"Prize '{removed['name']}' removed.")

    def _print_prize_list(self):
        for i, p in enumerate(self._prizes, start=1):
            print(f"  {i}. {p['name']}")

    def summary_text(self):
        lines = ["=== Rule Summary ==="]
        for i, p in enumerate(self._prizes, start=1):
            lines.append(
                f"{i}. {p['name']} | Quantity: {p['quantity']} | "
                f"Weight: {WEIGHT_LABELS[p['weight_rule']]} | "
                f"Repeat wins: {'allowed' if p['allow_duplicate'] else 'not allowed'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        return "\n".join(lines)

    def has_repeat_risk(self):
        return any(p["allow_duplicate"] for p in self._prizes)

    def _ask_positive_int(self, prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _ask_index(self, prompt, size):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
                if 1 <= value <= size:
                    return value - 1
            except ValueError:
                pass
            print(f"Please enter a number between 1 and {size}.")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            text = input(prompt).strip().lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please enter y or n.")
