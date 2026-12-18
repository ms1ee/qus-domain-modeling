"""Interactive lottery rule configuration."""


class RuleConfigurator:
    """Collects prize definitions from the user and confirms the draw rules."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def configure(self, employee_count=None):
        """Interactively configure prizes.

        Returns the confirmed list of prize dicts (in draw order), or None if the
        user cancels. Each prize dict has keys: "name", "quantity", "weight_rule",
        "allow_duplicate".
        """
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        print("  1 - Uniform weighting: every employee has an equal chance.")
        print("  2 - Points-based weighting: probability proportional to participation points.")
        print("  3 - Tenure-based weighting: probability proportional to length of employment.")
        print("  (Individual weight = individual metric value / total metric value)")

        while len(prizes) < self.MAX_PRIZES:
            print(f"\n-- Prize {len(prizes) + 1} --")
            prizes.append(self._input_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print("Maximum of 5 prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        self.show_summary(prizes, employee_count)

        while True:
            command = input(
                "[c] Confirm and start draw / [o] Adjust prize order / [x] Cancel: "
            ).strip().lower()
            if command == "c":
                return list(prizes)
            if command == "o":
                prizes = self._reorder(prizes)
                self.show_summary(prizes, employee_count)
            elif command == "x":
                print("Lottery configuration cancelled.")
                return None
            else:
                print("Invalid option, please enter c, o or x.")

    def show_summary(self, prizes, employee_count=None):
        """Print the rule summary, including repeated-winner risk warnings."""
        print("\n=== Rule Summary ===")
        if not prizes:
            print("No prizes configured.")
            return
        print(f"{'Order':<7}{'Prize':<20}{'Quantity':<10}{'Weighting':<26}{'Repeat allowed'}")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index:<7}{prize['name']:<20}{prize['quantity']:<10}"
                f"{self.WEIGHT_LABELS[prize['weight_rule']]:<26}"
                f"{'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        total_items = sum(prize["quantity"] for prize in prizes)
        print(f"Total number of prizes: {len(prizes)}")
        print(f"Total number of items: {total_items}")

        if any(prize["allow_duplicate"] for prize in prizes):
            print(
                "WARNING: Repeated winners are possible. Some prizes allow repeated wins, "
                "so one employee may win more than once."
            )
        if employee_count is not None and total_items > employee_count:
            print(
                "WARNING: Total number of items exceeds the number of employees; "
                "some prizes may not be drawable."
            )

    def _input_prize(self, existing):
        existing_names = {prize["name"] for prize in existing}

        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique.")
                continue
            break

        while True:
            raw = input("Number of items (positive integer): ").strip()
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")

        print("Weight calculation rule:")
        print("  1 - Uniform weighting")
        print("  2 - Points-based weighting")
        print("  3 - Tenure-based weighting")
        while True:
            choice = input("Select rule (1/2/3): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice]
                break
            print("Please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        print("Current prize order:")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")
        raw = input("Enter new order as numbers separated by commas (e.g. 2,1,3): ").strip()
        try:
            order = [int(part.strip()) for part in raw.split(",")]
        except ValueError:
            print("Invalid input. Order unchanged.")
            return prizes
        if sorted(order) != list(range(1, len(prizes) + 1)):
            print("Order must contain every prize number exactly once. Order unchanged.")
            return prizes
        return [prizes[i - 1] for i in order]

    @staticmethod
    def _ask_yes_no(question):
        while True:
            answer = input(f"{question} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")
