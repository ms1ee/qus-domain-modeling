"""Interactive lottery rule configuration."""


WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}


class LotteryConfigurator:
    """Collects prize configuration from the user."""

    MAX_PRIZES = 5

    def __init__(self, input_func=input):
        self._input = input_func

    def configure(self, employees):
        """Interactively configure prizes. Returns a list of prize dicts, or None if cancelled."""
        headcount = len(employees)
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        while True:
            print("\n1. Add prize")
            print("2. Reorder prizes")
            print("3. Remove a prize")
            print("4. Review and confirm")
            print("0. Cancel configuration")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._add_prize(prizes)
            elif choice == "2":
                self._reorder(prizes)
            elif choice == "3":
                self._remove(prizes)
            elif choice == "4":
                if not prizes:
                    print("No prizes configured yet. Please add at least one prize.")
                    continue
                self.print_summary(prizes, headcount)
                if self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
                    return [dict(prize) for prize in prizes]
            elif choice == "0":
                print("Configuration cancelled.")
                return None
            else:
                print("Invalid option, please try again.")

    def risk_detected(self, prizes):
        """Repeated winners are possible if any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in prizes)

    def print_summary(self, prizes, headcount):
        print("\n=== Rule Summary ===")
        for position, prize in enumerate(prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"{position}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self._rule_description(prize['weight_rule'])} | "
                f"repeat wins: {repeat_text}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        total_items = sum(prize["quantity"] for prize in prizes)
        if total_items > headcount:
            print(f"Warning: total prize items ({total_items}) exceed headcount ({headcount}); "
                  "some prizes may be terminated.")
        if self.risk_detected(prizes):
            print("Warning: there is a risk of repeated winners. "
                  "Some employees may win more than one prize.")

    def _rule_description(self, rule):
        for key_rule, description in WEIGHT_RULE_OPTIONS.values():
            if key_rule == rule:
                return description
        return rule

    def _add_prize(self, prizes):
        if len(prizes) >= self.MAX_PRIZES:
            print(f"A maximum of {self.MAX_PRIZES} prizes can be configured.")
            return

        existing_names = {prize["name"] for prize in prizes}
        while True:
            name = self._ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique.")
                continue
            break

        quantity = self._ask_positive_int("Number of items (positive integer): ")

        print("Weight calculation rule:")
        for key, (_, description) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {description}")
        while True:
            rule_choice = self._ask("Select weight rule (1/2/3): ")
            if rule_choice in WEIGHT_RULE_OPTIONS:
                weight_rule = WEIGHT_RULE_OPTIONS[rule_choice][0]
                break
            print("Invalid choice, please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"Prize '{name}' added.")

    def _reorder(self, prizes):
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._show_list(prizes)
        source = self._ask_position("Enter the current position of the prize to move: ", len(prizes))
        target = self._ask_position("Enter the new position: ", len(prizes))
        prize = prizes.pop(source - 1)
        prizes.insert(target - 1, prize)
        print("Prize order updated.")

    def _remove(self, prizes):
        if not prizes:
            print("No prizes to remove.")
            return
        self._show_list(prizes)
        position = self._ask_position("Enter the position of the prize to remove: ", len(prizes))
        removed = prizes.pop(position - 1)
        print(f"Prize '{removed['name']}' removed.")

    def _show_list(self, prizes):
        for position, prize in enumerate(prizes, start=1):
            print(f"  {position}. {prize['name']} (quantity: {prize['quantity']})")

    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _ask_positive_int(self, prompt):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value <= 0:
                print("The number of items must be a positive integer.")
                continue
            return value

    def _ask_position(self, prompt, size):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid position number.")
                continue
            if 1 <= value <= size:
                return value
            print(f"Position must be between 1 and {size}.")

    def _ask_yes_no(self, prompt):
        while True:
            text = self._ask(prompt).lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please answer y or n.")
