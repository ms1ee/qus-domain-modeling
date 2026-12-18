"""Interactive lottery rule configuration."""
from utils.console import ask, ask_positive_int, ask_yes_no

MAX_PRIZES = 5
WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (proportional to length of employment)"),
}
WEIGHT_RULE_LABELS = {rule: label for rule, label in WEIGHT_RULE_OPTIONS.values()}


class RuleConfigurator:
    """Collects prize configuration from the user and confirms the draw rules."""

    def __init__(self):
        self.prizes = []

    def configure(self):
        """Interactively configure up to MAX_PRIZES prizes. Returns the list of prize dicts."""
        self.prizes = []
        while len(self.prizes) < MAX_PRIZES:
            print(f"\n--- Configure prize {len(self.prizes) + 1} (maximum {MAX_PRIZES}) ---")
            prize = {
                "name": self._ask_name(),
                "quantity": ask_positive_int("Number of items (positive integer): "),
                "weight_rule": self._ask_weight_rule(),
                "allow_duplicate": ask_yes_no(
                    "Allow winners of this prize to win again in later prizes? (y/n): "
                ),
            }
            self.prizes.append(prize)
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize? (y/n): "):
                break
        return list(self.prizes)

    def _ask_name(self):
        while True:
            name = ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _ask_weight_rule(self):
        print("Weight rules:")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = ask("Select weight rule (1-3): ")
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice][0]
            print("Invalid choice, please enter 1, 2 or 3.")

    def has_repeat_risk(self):
        """Repeated winners are possible when a prize allows repeats and later prizes exist."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def print_summary(self, total_employees):
        print("\n=== Lottery Rule Summary ===")
        for index, prize in enumerate(self.prizes, start=1):
            print(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        total_items = sum(p["quantity"] for p in self.prizes)
        print(f"Total number of prizes: {len(self.prizes)}")
        print(f"Total number of items: {total_items} (eligible employees: {total_employees})")
        if total_items > total_employees:
            print("WARNING: total number of items exceeds the number of employees.")
        if self.has_repeat_risk():
            print(
                "WARNING: Repeated winners are possible. A prize that allows repeated wins "
                "does not remove its winners from later prizes."
            )

    def reorder_prizes(self):
        """Let the user move prizes to adjust the draw order."""
        print("Enter 'FROM TO' positions (e.g. '2 1') to move a prize; leave empty to finish.")
        while True:
            raw = ask("Move: ")
            if not raw:
                break
            parts = raw.split()
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                print("Invalid input. Use the format: FROM TO")
                continue
            source, target = int(parts[0]), int(parts[1])
            size = len(self.prizes)
            if not (1 <= source <= size and 1 <= target <= size):
                print(f"Positions must be between 1 and {size}.")
                continue
            prize = self.prizes.pop(source - 1)
            self.prizes.insert(target - 1, prize)
            print("Current order: " + ", ".join(p["name"] for p in self.prizes))

    def review_and_confirm(self, total_employees):
        """Show the rule summary, allow reordering, and ask for confirmation.

        Returns True if the user confirms and the draw should start.
        """
        if not self.prizes:
            print("No prizes configured.")
            return False
        while True:
            self.print_summary(total_employees)
            if not ask_yes_no("Adjust prize order? (y/n): "):
                break
            self.reorder_prizes()
        return ask_yes_no("Confirm and start the draw? (y/n): ")
