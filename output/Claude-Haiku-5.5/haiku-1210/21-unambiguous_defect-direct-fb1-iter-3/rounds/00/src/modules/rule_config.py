"""Lottery rule configuration: prizes, weighting rules, order and summary."""

from utils.console import ask_yes_no


WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_RULE_MENU = {"1": "equal", "2": "score", "3": "tenure"}
MAX_PRIZES = 5


class RuleConfig:
    """Holds the ordered list of prizes for one lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the prize list in draw order."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("Prize name must be unique.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("Invalid prize index.")
        del self._prizes[index]

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if not (0 <= from_index < len(self._prizes) and 0 <= to_index < len(self._prizes)):
            raise ValueError("Invalid prize index.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def reorder(self, permutation):
        """Reorder prizes by a 1-based permutation such as [2, 1, 3]."""
        if sorted(permutation) != list(range(1, len(self._prizes) + 1)):
            raise ValueError("Order must be a permutation of all prize numbers.")
        self._prizes = [self._prizes[i - 1] for i in permutation]

    def has_repeat_risk(self):
        """A repeated-winner risk exists when a prize allows repeats and there are several prizes."""
        return len(self._prizes) >= 2 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self):
        lines = ["", "=== Lottery Rule Summary ==="]
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat winners allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Risk of repeated winners - a person may win more than one prize "
                "because some prizes allow repeated wins."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Interactive configuration
    # ------------------------------------------------------------------ #
    def configure_interactively(self):
        """Ask the user for prizes, order and confirmation. Returns True to start the draw."""
        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        print("  1. Uniform weighting  - every employee has an equal chance")
        print("  2. Points-based       - probability proportional to participation points")
        print("  3. Tenure-based       - probability proportional to length of employment")
        print("  (individual weight = individual metric / total metric)")
        print(f"You may add up to {MAX_PRIZES} prizes. Leave the name empty to finish.\n")

        while len(self._prizes) < MAX_PRIZES:
            name = input(f"Prize {len(self._prizes) + 1} name (blank to finish): ").strip()
            if not name:
                if self._prizes:
                    break
                print("At least one prize is required.")
                continue
            if any(p["name"] == name for p in self._prizes):
                print("Prize name must be unique.")
                continue
            quantity = self._ask_quantity()
            weight_rule = self._ask_weight_rule()
            allow_duplicate = ask_yes_no("Allow repeated wins for this prize (winners stay in later pools)?")
            try:
                self.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as exc:
                print(f"Invalid prize: {exc}")
                continue
            print(f"Prize '{name}' added.\n")

        if len(self._prizes) > 1 and ask_yes_no("Adjust the draw order?"):
            self._ask_reorder()

        print(self.summary_text())
        return ask_yes_no("\nConfirm the rules and start the draw?")

    @staticmethod
    def _ask_quantity():
        while True:
            text = input("Number of items (positive integer): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            print("Please enter a positive integer.")

    @staticmethod
    def _ask_weight_rule():
        while True:
            choice = input("Weight rule (1: Uniform, 2: Points, 3: Tenure): ").strip()
            if choice in WEIGHT_RULE_MENU:
                return WEIGHT_RULE_MENU[choice]
            print("Please enter 1, 2 or 3.")

    def _ask_reorder(self):
        self._show_order()
        while True:
            text = input("Enter new order as numbers separated by commas (e.g. 2,1,3): ").strip()
            try:
                permutation = [int(x) for x in text.split(",") if x.strip()]
                self.reorder(permutation)
                print("Draw order updated.")
                return
            except ValueError:
                print("Invalid order. Each prize number must appear exactly once.")

    def _show_order(self):
        print("Current draw order:")
        for index, prize in enumerate(self._prizes, start=1):
            print(f"  {index}. {prize['name']}")
