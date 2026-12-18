"""Lottery rule configuration: prizes, weighting rules, summary and confirmation."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_CHOICES.values()}


class RuleConfigurator:
    """Interactive configuration of lottery prizes."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    def configure(self):
        """Run the configuration menu.

        Returns the confirmed list of prize dicts, or None if the user
        goes back without starting a draw.
        """
        while True:
            self._print("\n--- Lottery Rule Configuration ---")
            self._print("1. Add prize")
            self._print("2. Adjust prize order")
            self._print("3. Remove prize")
            self._print("4. Review rules and confirm")
            self._print("0. Back to main menu")
            choice = self._input("Select an option: ").strip()
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._adjust_order()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                if not self.prizes:
                    self._print("No prizes configured yet.")
                    continue
                self._print(self.summary_text())
                if self._confirm("Confirm rules and proceed to the draw? (y/n): "):
                    return [dict(prize) for prize in self.prizes]
            elif choice == "0":
                return None
            else:
                self._print("Invalid option, please try again.")

    def summary_text(self):
        """Return the rule summary including prize list, count and risk warning."""
        lines = ["", "=== Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"Repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: There is a risk of repeated winners. A prize allowing repeated wins "
                "is drawn before another prize, so its winners may win again later."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    def has_repeat_risk(self):
        """True if a prize allowing repeats is followed by another prize."""
        for index, prize in enumerate(self.prizes):
            if prize["allow_duplicate"] and index < len(self.prizes) - 1:
                return True
        return False

    def _confirm(self, prompt):
        return self._input(prompt).strip().lower() in ("y", "yes")

    def _add_prize(self):
        if len(self.prizes) >= MAX_PRIZES:
            self._print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = self._input("Prize name (must be unique): ").strip()
        if not name:
            self._print("Prize name cannot be empty.")
            return
        if any(prize["name"] == name for prize in self.prizes):
            self._print("Prize name already exists.")
            return
        quantity_text = self._input("Number of items (positive integer): ").strip()
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            self._print("Number of items must be a positive integer.")
            return
        self._print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_CHOICES.items():
            self._print(f"  {key}. {label}")
        weight_choice = self._input("Select weight rule (1/2/3): ").strip()
        if weight_choice not in WEIGHT_CHOICES:
            self._print("Invalid weight rule selection.")
            return
        duplicate_text = self._input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        if duplicate_text not in ("y", "yes", "n", "no"):
            self._print("Please answer y or n.")
            return
        self.prizes.append(
            {
                "name": name,
                "quantity": int(quantity_text),
                "weight_rule": WEIGHT_CHOICES[weight_choice][0],
                "allow_duplicate": duplicate_text in ("y", "yes"),
            }
        )
        self._print(f"Prize '{name}' added.")

    def _adjust_order(self):
        if len(self.prizes) < 2:
            self._print("At least two prizes are required to change the order.")
            return
        self._show_prizes()
        order_text = self._input("Enter new order as numbers separated by commas (e.g. 2,1): ")
        try:
            order = [int(part.strip()) for part in order_text.split(",")]
        except ValueError:
            self._print("Invalid order input.")
            return
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            self._print("Order must contain each prize number exactly once.")
            return
        self.prizes = [self.prizes[index - 1] for index in order]
        self._print("Prize order updated.")

    def _remove_prize(self):
        if not self.prizes:
            self._print("No prizes to remove.")
            return
        self._show_prizes()
        index_text = self._input("Enter the prize number to remove: ").strip()
        if not index_text.isdigit() or not (1 <= int(index_text) <= len(self.prizes)):
            self._print("Invalid prize number.")
            return
        removed = self.prizes.pop(int(index_text) - 1)
        self._print(f"Removed prize '{removed['name']}'.")

    def _show_prizes(self):
        for index, prize in enumerate(self.prizes, start=1):
            self._print(f"{index}. {prize['name']} (items: {prize['quantity']}, "
                        f"weighting: {WEIGHT_LABELS[prize['weight_rule']]}, "
                        f"repeats: {'yes' if prize['allow_duplicate'] else 'no'})")
