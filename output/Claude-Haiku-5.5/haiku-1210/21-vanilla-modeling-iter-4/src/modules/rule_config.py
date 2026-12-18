"""Lottery rule configuration: prizes, weighting rules, order and summary."""

MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}


class RuleConfigurator:
    """Interactively configures prizes for a lottery."""

    def __init__(self, input_func=input):
        self._input = input_func
        self.prizes = []

    # ----------------------------------------------------------- input helpers
    def _ask(self, text):
        return self._input(text).strip()

    def ask_yes_no(self, text):
        while True:
            answer = self._ask(f"{text} (y/n): ").lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    # --------------------------------------------------------------- configure
    def configure(self):
        """Configure up to MAX_PRIZES prizes and return the prize list."""
        self.prizes = []
        print(f"You can configure up to {MAX_PRIZES} prizes.")
        while len(self.prizes) < MAX_PRIZES:
            prize = self._ask_prize(len(self.prizes) + 1)
            self.prizes.append(prize)
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self.ask_yes_no("Add another prize?"):
                break
        for index, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = index
        return list(self.prizes)

    def _ask_prize(self, index):
        print(f"--- Prize {index} ---")
        name = self._ask_unique_name()
        quantity = self._ask_quantity()
        rule, label = self._ask_weight_rule()
        allow_duplicate = self.ask_yes_no(
            "Allow winners of this prize to win again in later prizes?"
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "weight_label": label,
            "allow_duplicate": allow_duplicate,
            "draw_order": index,
        }

    def _ask_unique_name(self):
        while True:
            name = self._ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print("Prize name must be unique.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items: ")
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        while True:
            choice = self._ask("Select a weight rule (1-3): ")
            if choice in WEIGHT_OPTIONS:
                return WEIGHT_OPTIONS[choice]
            print("Please enter 1, 2 or 3.")

    # ------------------------------------------------------------ order/summary
    def adjust_order(self):
        """Let the user reorder the prizes."""
        if len(self.prizes) < 2:
            print("Only one prize configured; order unchanged.")
            return
        while True:
            print("Current draw order:")
            for index, prize in enumerate(self.prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = self._ask(
                "Enter the new order as numbers separated by commas (e.g. 2,1,3), or press Enter to keep: "
            )
            if not text:
                return
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, len(self.prizes) + 1)):
                print("Invalid order. Each prize number must appear exactly once.")
                continue
            self.prizes = [self.prizes[i - 1] for i in order]
            for index, prize in enumerate(self.prizes, start=1):
                prize["draw_order"] = index
            print("Draw order updated.")
            return

    def has_repeat_winner_risk(self):
        """Repeated winners are possible if any prize allows repeated wins."""
        return any(p["allow_duplicate"] for p in self.prizes)

    def build_summary(self):
        """Return the rule summary as printable lines."""
        lines = ["=== Lottery Rule Summary ===", f"Total prizes: {len(self.prizes)}"]
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {prize['weight_label']} | repeated wins: {repeat_text}"
            )
        return lines
