"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}

WEIGHT_LABELS = {
    "equal": "Uniform",
    "score": "Points-based (inverse)",
    "tenure": "Tenure-based",
}


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def configure(self, employee_count):
        """Interactively build the prize list.

        Returns a list of prize dicts (keys: name, quantity, weight_rule, allow_duplicate),
        or None if the user does not confirm the draw.
        """
        print("==== Lottery Rule Configuration ====")
        print("Weighting rules:")
        print("  1 - Uniform weighting: every employee has an equal chance.")
        print("  2 - Points-based weighting: probability is inversely proportional to participation points.")
        print("  3 - Tenure-based weighting: probability is proportional to length of employment")
        print("      (individual weight = individual value / total value).")
        print()

        prizes = []
        while len(prizes) < MAX_PRIZES:
            prizes.append(self._read_prize(prizes))
            if len(prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break

        if self._ask_yes_no("Adjust the prize order?", default=False):
            prizes = self._reorder(prizes)

        self._print_summary(prizes, employee_count)

        if self._ask_yes_no("Confirm the rules and start the draw?", default=True):
            return prizes
        return None

    def _read_prize(self, existing):
        print(f"--- Prize #{len(existing) + 1} ---")
        existing_names = {p["name"] for p in existing}

        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in existing_names:
                print("Prize name must be unique.")
            else:
                break

        quantity = self._read_positive_int("Number of items: ")

        print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_OPTIONS.items():
            print(f"  {key} - {label}")
        while True:
            choice = input("Select weight rule (1/2/3): ").strip()
            if choice in WEIGHT_OPTIONS:
                weight_rule = WEIGHT_OPTIONS[choice][0]
                break
            print("Please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no(
            "Allow employees who already won a prize to win this prize again?", default=False
        )

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    @staticmethod
    def _read_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    @staticmethod
    def _ask_yes_no(question, default=False):
        suffix = " [Y/n]: " if default else " [y/N]: "
        while True:
            answer = input(question + suffix).strip().lower()
            if answer == "":
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _reorder(self, prizes):
        if len(prizes) < 2:
            return prizes
        while True:
            print("Current prize order:")
            for index, prize in enumerate(prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = input("Enter new order as numbers separated by commas (e.g., 2,1,3), or press Enter to keep: ").strip()
            if not text:
                return prizes
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("Invalid input.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("The order must contain every prize number exactly once.")
                continue
            return [prizes[i - 1] for i in order]

    def _print_summary(self, prizes, employee_count):
        print()
        print("==== Rule Summary ====")
        for index, prize in enumerate(prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {WEIGHT_LABELS[prize['weight_rule']]} | Repeat wins: {repeat_text}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        print(f"Employees in pool: {employee_count}")

        if self.has_repeat_risk(prizes):
            print("WARNING: There is a risk of repeated winners. Some prizes allow employees who "
                  "already won an earlier prize to win again.")
        else:
            print("No risk of repeated winners.")
        print()

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeat wins are possible when a non-first prize allows duplicates."""
        return any(prize["allow_duplicate"] for prize in prizes[1:])
