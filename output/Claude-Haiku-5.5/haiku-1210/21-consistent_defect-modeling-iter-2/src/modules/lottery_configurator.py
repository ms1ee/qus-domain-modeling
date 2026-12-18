"""Interactive configuration of prizes and lottery rules."""


class LotteryConfigurator:
    """Collects prize configuration from the user and confirms the draw."""

    MAX_PRIZES = 5
    RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def configure(self, employee_count):
        """Run the interactive configuration.

        Returns a list of prize dicts (in draw order) or None if the user cancels.
        """
        print()
        print("---- Lottery Rule Configuration ----")
        print(f"Employees in list: {employee_count}")
        print("Weighting rules:")
        print("  1. Uniform weighting : every employee has an equal chance.")
        print("  2. Points-based      : probability inversely proportional to participation points.")
        print("  3. Tenure-based      : probability proportional to length of employment")
        print("                         (weight = individual value / total value).")
        print(f"You may add up to {self.MAX_PRIZES} prizes.")

        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            print(f"\n-- Prize {len(prizes) + 1} --")
            name = self._ask_prize_name(prizes)
            quantity = self._ask_positive_int("Number of items: ")
            rule = self._ask_rule()
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
            prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_duplicate,
            })
            if len(prizes) >= self.MAX_PRIZES:
                print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        if not prizes:
            return None

        prizes = self._adjust_order(prizes)
        for position, prize in enumerate(prizes, start=1):
            prize["display_order"] = position

        self.show_summary(prizes, employee_count)
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return None
        return prizes

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible when repeats are allowed and more than one prize exists."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def show_summary(self, prizes, employee_count=None):
        print("\n---- Rule Summary ----")
        print(f"{'Order':<7}{'Prize':<20}{'Qty':>5}  {'Weighting':<24}{'Repeat Allowed'}")
        for position, prize in enumerate(prizes, start=1):
            print(
                f"{position:<7}{prize['name']:<20}{prize['quantity']:>5}  "
                f"{self.RULE_LABELS[prize['weight_rule']]:<24}"
                f"{'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of items: {total_items}")
        if employee_count is not None and total_items > employee_count:
            print("Warning: total number of items exceeds the number of employees.")
        if self.has_repeat_risk(prizes):
            print(
                "WARNING: Risk of repeated winners - some prizes allow repeated wins, "
                "so one employee may win more than one prize."
            )

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            return prizes
        while True:
            raw = input(
                "Enter new prize order as numbers separated by commas (e.g. 2,1,3), "
                "or press Enter to keep the current order: "
            ).strip()
            if not raw:
                return prizes
            try:
                order = [int(part.strip()) for part in raw.split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print(f"Order must contain each number from 1 to {len(prizes)} exactly once.")
                continue
            return [prizes[i - 1] for i in order]

    def _ask_prize_name(self, existing):
        existing_names = {p["name"] for p in existing}
        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in existing_names:
                print("Prize name must be unique. Please enter another name.")
            else:
                return name

    def _ask_positive_int(self, prompt):
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_rule(self):
        print("Weighting rule: 1 = Uniform, 2 = Points-based, 3 = Tenure-based")
        while True:
            choice = input("Select weighting rule (1/2/3): ").strip()
            if choice in self.RULE_CHOICES:
                return self.RULE_CHOICES[choice]
            print("Invalid choice. Please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
