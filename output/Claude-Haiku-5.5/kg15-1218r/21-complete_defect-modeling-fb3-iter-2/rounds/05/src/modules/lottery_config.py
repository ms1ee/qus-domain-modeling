"""Interactive lottery rule configuration."""


class LotteryConfigurator:
    """Collects prize configuration from the user and shows a rule summary."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self, input_func=None):
        self._input = input_func or input

    # ------------------------------------------------------------------
    # Main configuration flow
    # ------------------------------------------------------------------
    def configure(self):
        """Run the configuration dialog.

        Returns the list of prize dicts (in draw order) when the user confirms,
        otherwise None.
        """
        self._print_weighting_explanation()
        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            print(f"\n--- Prize {len(prizes) + 1} ---")
            prizes.append(self._read_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print("Maximum of 5 prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break

        if len(prizes) > 1 and self._ask_yes_no("Adjust the prize draw order?", default=False):
            prizes = self._reorder(prizes)

        self.show_summary(prizes)
        if not self._ask_yes_no("Confirm the configuration and start the draw?", default=False):
            return None
        return prizes

    def show_summary(self, prizes):
        """Print the rule summary. Returns True if a repeated-winner risk exists."""
        print("\n=== Lottery Rule Summary ===")
        for order, prize in enumerate(prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"  {order}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        print(f"Total number of prizes: {len(prizes)}")

        risk = any(prize["allow_duplicate"] for prize in prizes)
        if risk:
            print("WARNING: Repeated winners may occur. Some prizes allow the same employee to win more than once.")
        else:
            print("No repeated-winner risk: winners will be removed from later prizes.")
        return risk

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    def _print_weighting_explanation(self):
        print("\n=== Weighting Rules ===")
        print("  1. Uniform weighting   : every employee has an equal chance.")
        print("  2. Points-based weighting: probability proportional to participation points.")
        print("  3. Tenure-based weighting: probability proportional to length of employment.")
        print("  Individual weight = individual metric value / total metric value.")

    def _read_prize(self, existing):
        name = self._read_unique_name(existing)
        quantity = self._read_positive_int("Number of items: ")
        print("Weighting rule:")
        print("  1. Uniform weighting")
        print("  2. Points-based weighting")
        print("  3. Tenure-based weighting")
        rule = None
        while rule is None:
            choice = self._input("Select weighting rule (1/2/3): ").strip()
            rule = self.RULE_OPTIONS.get(choice)
            if rule is None:
                print("Invalid choice, please enter 1, 2 or 3.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?", default=False)
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _read_unique_name(self, existing):
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique.")
                continue
            return name

    def _read_positive_int(self, prompt):
        while True:
            text = self._input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_yes_no(self, prompt, default=False):
        suffix = " [Y/n]: " if default else " [y/N]: "
        while True:
            answer = self._input(prompt + suffix).strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _reorder(self, prizes):
        print("\nCurrent draw order:")
        for order, prize in enumerate(prizes, start=1):
            print(f"  {order}. {prize['name']}")
        while True:
            text = self._input("Enter the new order as numbers separated by commas (e.g. 2,1,3): ").strip()
            try:
                indices = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("Invalid input, please enter numbers separated by commas.")
                continue
            if sorted(indices) != list(range(1, len(prizes) + 1)):
                print(f"Each number from 1 to {len(prizes)} must be used exactly once.")
                continue
            return [prizes[index - 1] for index in indices]
