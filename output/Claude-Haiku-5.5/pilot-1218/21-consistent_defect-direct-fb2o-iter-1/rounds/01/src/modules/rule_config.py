"""Lottery rule configuration: prizes, weight rules, order adjustment."""

MAX_PRIZES = 5

RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

RULE_LABELS = {
    "equal": "Uniform weighting (equal chance)",
    "score": "Points-based weighting (inversely proportional to points)",
    "tenure": "Tenure-based weighting (proportional to months employed)",
}


class RuleConfigurator:
    """Interactively configures prizes for the lottery."""

    def configure(self):
        """Configure prizes interactively.

        Returns a list of prize dicts after the user confirms, or None if cancelled.
        """
        prizes = []
        while True:
            prizes.append(self._input_prize(len(prizes) + 1, prizes))
            if len(prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._yes_no("Add another prize? (y/n): "):
                break

        self.show_summary(prizes)
        if not self._yes_no("Confirm rules and proceed to the draw? (y/n): "):
            print("Rule configuration cancelled.")
            return None
        return prizes

    def adjust_order(self, prizes):
        """Optionally reorder prizes. Returns the (possibly reordered) list."""
        if not self._yes_no("Adjust prize draw order? (y/n): "):
            return prizes
        print("Current order:")
        for i, prize in enumerate(prizes, start=1):
            print(f"  {i}. {prize['name']}")
        while True:
            raw = input("Enter new order as numbers separated by spaces (e.g. 2 1 3): ").strip()
            tokens = raw.replace(",", " ").split()
            try:
                indices = [int(t) for t in tokens]
            except ValueError:
                print("Invalid input: please enter numbers only.")
                continue
            if sorted(indices) != list(range(1, len(prizes) + 1)):
                print(f"Invalid order: must contain each number 1-{len(prizes)} exactly once.")
                continue
            reordered = [prizes[i - 1] for i in indices]
            print("Prize order updated.")
            return reordered

    def show_summary(self, prizes):
        """Print the rule summary, including repeated-winner risk."""
        print("\n===== Rule Summary =====")
        for i, prize in enumerate(prizes, start=1):
            dup = "Yes" if prize["allow_duplicate"] else "No"
            print(
                f"{i}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {RULE_LABELS[prize['weight_rule']]} | Repeat wins allowed: {dup}"
            )
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of prizes: {len(prizes)} (total items: {total_items})")
        if any(p["allow_duplicate"] for p in prizes):
            print(
                "WARNING: Repeated winners are possible. Some employees may win more than one prize."
            )
        else:
            print("No risk of repeated winners: repeat wins are not allowed for any prize.")
        print("========================\n")

    def _input_prize(self, index, existing):
        print(f"\n--- Configure prize {index} ---")
        existing_names = {p["name"] for p in existing}
        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in existing_names:
                print("Prize name must be unique.")
            else:
                break

        while True:
            raw = input("Number of items (positive integer): ").strip()
            try:
                quantity = int(raw)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if quantity <= 0:
                print("Number of items must be positive.")
                continue
            break

        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance for everyone)")
        print("  2. Points-based weighting (probability inversely proportional to points)")
        print("  3. Tenure-based weighting (probability proportional to months employed)")
        while True:
            choice = input("Select 1-3: ").strip()
            if choice in RULE_CHOICES:
                weight_rule = RULE_CHOICES[choice]
                break
            print("Invalid choice.")

        allow_duplicate = self._yes_no("Allow repeated wins for this prize? (y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
