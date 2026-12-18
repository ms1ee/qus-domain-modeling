RULE_CHOICES = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Configures the prizes and weighting rules of a lottery."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []

    # ----- programmatic API ----------------------------------------------
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError("Prize name must be unique.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError("Maximum of 5 prizes allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize index.")
        return self.prizes.pop(index)

    def reorder_prizes(self, order):
        if sorted(order) != list(range(len(self.prizes))):
            raise ValueError("Invalid order: every prize position must appear exactly once.")
        self.prizes = [self.prizes[i] for i in order]

    def total_quantity(self):
        return sum(p["quantity"] for p in self.prizes)

    def has_repeat_risk(self):
        return any(p["allow_duplicate"] for p in self.prizes)

    def summary_text(self, employee_count=None):
        lines = ["", "=== Rule Summary ==="]
        for idx, p in enumerate(self.prizes, start=1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"{idx}. {p['name']} | quantity: {p['quantity']} | "
                f"weighting: {RULE_LABELS[p['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(f"Total winner slots: {self.total_quantity()}")
        if employee_count is not None and self.total_quantity() > employee_count \
                and not self.has_repeat_risk():
            lines.append(
                "WARNING: Winner slots exceed the number of employees; "
                "some prizes will be terminated for lack of candidates."
            )
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners - some prizes allow repeat wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    # ----- interactive configuration -------------------------------------
    def _print_current(self):
        print("\n--- Current Prize List ---")
        if not self.prizes:
            print("(no prizes configured)")
        for idx, p in enumerate(self.prizes, start=1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            print(
                f"{idx}. {p['name']} | quantity: {p['quantity']} | "
                f"weighting: {RULE_LABELS[p['weight_rule']]} | repeat wins: {repeat}"
            )

    def _add_prize_interactive(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            print("Maximum of 5 prizes reached.")
            return
        name = input("Prize name: ").strip()
        if not name:
            print("Error: prize name cannot be empty.")
            return
        if any(p["name"] == name for p in self.prizes):
            print("Error: prize name must be unique.")
            return
        qty_text = input("Number of items (positive integer): ").strip()
        try:
            quantity = int(qty_text)
        except ValueError:
            print("Error: number of items must be an integer.")
            return
        if quantity <= 0:
            print("Error: number of items must be positive.")
            return
        print("Weighting rules:")
        print("  [1] Uniform weighting (every employee has an equal chance)")
        print("  [2] Points-based weighting (probability proportional to points)")
        print("  [3] Tenure-based weighting (probability proportional to tenure)")
        rule_choice = input("Select weighting rule [1-3]: ").strip()
        if rule_choice not in RULE_CHOICES:
            print("Error: invalid weighting rule.")
            return
        dup = input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        if dup not in ("y", "n"):
            print("Error: please answer y or n.")
            return
        try:
            self.add_prize(name, quantity, RULE_CHOICES[rule_choice][0], dup == "y")
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _remove_interactive(self):
        if not self.prizes:
            print("No prizes to remove.")
            return
        text = input("Enter the prize number to remove: ").strip()
        try:
            index = int(text) - 1
            removed = self.remove_prize(index)
            print(f"Removed prize: {removed['name']}")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_interactive(self):
        if len(self.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        text = input(
            f"Enter the new order as positions separated by spaces "
            f"(1-{len(self.prizes)}, e.g. '2 1'): "
        ).strip()
        try:
            order = [int(x) - 1 for x in text.split()]
            self.reorder_prizes(order)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def configure_interactively(self, employee_count=None):
        """Runs the configuration menu. Returns prize dicts when confirmed, else None."""
        while True:
            self._print_current()
            print("\nOptions: [1] Add prize  [2] Remove prize  [3] Change prize order  "
                  "[4] Finish configuration  [0] Cancel")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._remove_interactive()
            elif choice == "3":
                self._reorder_interactive()
            elif choice == "4":
                if not self.prizes:
                    print("Please add at least one prize.")
                    continue
                print(self.summary_text(employee_count))
                confirm = input("\nConfirm and start the draw? (y/n): ").strip().lower()
                if confirm == "y":
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                print("Invalid option.")
