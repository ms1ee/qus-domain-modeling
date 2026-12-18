"""Lottery rule configuration."""
from utils.formatting import ask_positive_int, ask_text, ask_yes_no, format_table

MAX_PRIZES = 5
VALID_RULES = ("equal", "score", "tenure")
RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}
RULE_LABELS = {"equal": "Uniform", "score": "Points", "tenure": "Tenure"}


class RuleConfigurator:
    """Interactively configures prizes and confirms the lottery rules."""

    def configure(self, employee_count):
        """Configure prizes. Returns the confirmed prize list, or None if cancelled."""
        prizes = []
        print("\n----- Lottery Rule Configuration -----")
        print(f"Maximum number of prizes: {MAX_PRIZES}")
        while len(prizes) < MAX_PRIZES:
            prize = self._input_prize(prizes)
            prizes.append(prize)
            print(f"Prize '{prize['name']}' added.")
            if len(prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize? (y/N): "):
                break

        if ask_yes_no("Adjust prize order? (y/N): "):
            prizes = self._reorder(prizes)

        self.show_summary(prizes, employee_count)
        if ask_yes_no("Confirm the rules and start the draw? (y/N): "):
            return prizes
        print("Rules not confirmed. Draw cancelled.")
        return None

    def _input_prize(self, existing):
        existing_names = {p["name"] for p in existing}
        while True:
            name = ask_text(f"Prize {len(existing) + 1} name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique.")
                continue
            break

        quantity = ask_positive_int(f"Number of items for '{name}': ")

        print("Weight calculation rule:")
        for key, (_, description) in RULE_OPTIONS.items():
            print(f"  {key}. {description}")
        while True:
            choice = ask_text("Select weight rule (1-3): ")
            if choice in RULE_OPTIONS:
                weight_rule = RULE_OPTIONS[choice][0]
                break
            print("Invalid choice. Please enter 1, 2 or 3.")

        allow_duplicate = ask_yes_no(
            "Allow winners of this prize to be eligible for later prizes? (y/N): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        while True:
            print("Current prize order:")
            for idx, prize in enumerate(prizes, start=1):
                print(f"  {idx}. {prize['name']}")
            text = ask_text("Enter the new order as numbers separated by spaces (blank to finish): ")
            if not text:
                return prizes
            try:
                order = [int(x) for x in text.split()]
            except ValueError:
                print("Invalid input. Please enter numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("Invalid order. Each prize number must appear exactly once.")
                continue
            prizes = [prizes[i - 1] for i in order]

    def show_summary(self, prizes, employee_count):
        """Print the rule summary and repeated-winner warnings."""
        print("\n----- Rule Summary -----")
        rows = [
            [idx, p["name"], p["quantity"], RULE_LABELS[p["weight_rule"]],
             "Yes" if p["allow_duplicate"] else "No"]
            for idx, p in enumerate(prizes, start=1)
        ]
        print(format_table(["No.", "Prize", "Items", "Weighting", "Repeat allowed"], rows))
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of prizes: {len(prizes)}")
        print(f"Total number of items: {total_items}")
        if total_items > employee_count:
            print("Warning: total number of items exceeds the number of employees.")
        risky = self.repeat_risk_prizes(prizes)
        if risky:
            print("Warning: risk of repeated winners. Winners of the following prize(s) may "
                  "win later prizes again: " + ", ".join(risky))
        else:
            print("No risk of repeated winners detected.")
        print("------------------------")

    @staticmethod
    def repeat_risk_prizes(prizes):
        """Return names of prizes whose winners may win later prizes again."""
        risky = []
        for idx, prize in enumerate(prizes):
            if prize["allow_duplicate"] and idx < len(prizes) - 1:
                risky.append(prize["name"])
        return risky
