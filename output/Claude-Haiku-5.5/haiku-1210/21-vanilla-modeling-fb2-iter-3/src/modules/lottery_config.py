"""Interactive lottery rule configuration: prizes, weighting rules, order and confirmation."""

import re


MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryConfigurator:
    """Collects prize configuration from the user and produces the draw configuration."""

    def __init__(self, input_func=input):
        self._input = input_func
        self.prizes = []
        self.confirmed = False

    def configure(self, employee_count):
        """Run the configuration dialog. Returns True if the user confirmed the draw."""
        self.prizes = []
        self.confirmed = False

        print("\n=== Lottery Rule Configuration ===")
        print(f"Employees available: {employee_count}")
        print(f"You can add up to {MAX_PRIZES} prizes.")

        while len(self.prizes) < MAX_PRIZES:
            print(f"\n-- Prize {len(self.prizes) + 1} --")
            self.prizes.append(self._read_prize())
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        self._reorder_prizes()

        print(self.rule_summary())
        self.confirmed = self._ask_yes_no("Confirm the rules and start the draw?")
        return self.confirmed

    def _read_prize(self):
        existing_names = {prize["name"] for prize in self.prizes}

        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique.")
                continue
            break

        while True:
            text = self._input("Number of items (positive integer): ").strip()
            try:
                quantity = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if quantity <= 0:
                print("Please enter a positive integer.")
                continue
            break

        print("Weight calculation rule:")
        print("  1) Uniform weighting (every employee has an equal chance)")
        print("  2) Points-based weighting (probability proportional to participation points)")
        print("  3) Tenure-based weighting (probability proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            choice = self._input("Select 1, 2 or 3: ").strip()
            weight_rule = WEIGHT_RULE_CHOICES.get(choice)
            if weight_rule is None:
                print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder_prizes(self):
        if len(self.prizes) < 2:
            return

        while True:
            print("\nCurrent draw order:")
            for index, prize in enumerate(self.prizes, start=1):
                print(f"  {index}. {prize['name']}")
            raw = self._input(
                "Enter new draw order as numbers separated by commas (e.g. 2,1), or press Enter to keep: "
            ).strip()
            if not raw:
                return
            try:
                order = [int(item) for item in re.split(r"[,\s]+", raw) if item]
            except ValueError:
                print("Invalid order.")
                continue
            if sorted(order) != list(range(1, len(self.prizes) + 1)):
                print("Invalid order: each prize number must appear exactly once.")
                continue
            self.prizes = [self.prizes[index - 1] for index in order]
            return

    def has_repeat_risk(self):
        """A risk of repeated winners exists when any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    def rule_summary(self):
        lines = ["", "=== Lottery Rule Summary ===", f"Total prizes: {len(self.prizes)}"]
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | repeated wins: {repeat_text}"
            )
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners. Some prizes allow repeated wins, "
                "so one employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(f"{prompt} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
