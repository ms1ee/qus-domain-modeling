"""Lottery rule configuration: prizes, weighting rules and confirmation."""

from utils.console import ask, ask_int, ask_yes_no

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfig:
    """Holds and validates the list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """A copy of the configured prizes, in draw order."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError on invalid configuration."""
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"at most {MAX_PRIZES} prizes can be configured")
        name = str(name).strip()
        if not name:
            raise ValueError("prize name must not be empty")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"prize name '{name}' already exists")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("number of items must be a positive integer")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("weight rule must be 'equal', 'score' or 'tenure'")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("invalid prize index")
        return self._prizes.pop(index)

    def move_prize(self, old_index, new_index):
        """Move a prize from old_index to new_index (zero-based)."""
        if not (0 <= old_index < len(self._prizes) and 0 <= new_index < len(self._prizes)):
            raise ValueError("invalid prize index")
        self._prizes.insert(new_index, self._prizes.pop(old_index))

    def has_duplicate_risk(self):
        """True if any prize allows repeated wins, so one person may win several prizes."""
        return any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self):
        """Return the rule summary: prize list, total count and duplicate risk."""
        lines = ["=== Lottery Rule Summary ===", "Prize list (draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, 1):
            lines.append(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_duplicate_risk():
            lines.append("WARNING: There is a risk of repeated winners, because some prizes allow repeated wins.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    def interactive_configure(self):
        """Run the interactive configuration menu.

        Returns True if the user confirmed the rules and wants to start the draw.
        """
        while True:
            print("\n--- Lottery Rule Configuration ---")
            print("1. Add prize")
            print("2. Change prize order")
            print("3. Remove prize")
            print("4. Review rules and start draw")
            print("0. Cancel")
            choice = ask("Select an option: ")
            if choice == "1":
                self._interactive_add()
            elif choice == "2":
                self._interactive_reorder()
            elif choice == "3":
                self._interactive_remove()
            elif choice == "4":
                if not self._prizes:
                    print("Please add at least one prize before drawing.")
                    continue
                print(self.summary_text())
                if ask_yes_no("Confirm the rules and start the draw?"):
                    return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _interactive_add(self):
        if len(self._prizes) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = ask("Prize name: ")
        quantity = ask_int("Number of items (positive integer): ", minimum=1)
        print("Weight rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability inversely proportional to points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule = None
        while rule is None:
            rule = WEIGHT_RULE_MENU.get(ask("Select weight rule (1-3): "))
            if rule is None:
                print("Invalid option.")
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            prize = self.add_prize(name, quantity, rule, allow_duplicate)
            print(f"Prize '{prize['name']}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _interactive_reorder(self):
        if len(self._prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        print(self.summary_text())
        old = ask_int("Prize number to move: ", minimum=1) - 1
        new = ask_int("New position: ", minimum=1) - 1
        try:
            self.move_prize(old, new)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Cannot change order: {exc}")

    def _interactive_remove(self):
        if not self._prizes:
            print("No prizes to remove.")
            return
        print(self.summary_text())
        index = ask_int("Prize number to remove: ", minimum=1) - 1
        try:
            removed = self.remove_prize(index)
            print(f"Prize '{removed['name']}' removed.")
        except ValueError as exc:
            print(f"Cannot remove prize: {exc}")
