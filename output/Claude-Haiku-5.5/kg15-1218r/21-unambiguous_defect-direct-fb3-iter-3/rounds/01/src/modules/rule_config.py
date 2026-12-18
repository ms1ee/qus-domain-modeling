"""Lottery rule configuration: prizes, weighting rules, order and summary."""

from utils.console import ask, ask_yes_no

MAX_PRIZES = 5
WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to months of employment)"),
}
WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_CHOICES.values()}


class RuleConfigurator:
    """Interactively configures prizes and related lottery rules."""

    def configure(self):
        """Ask the user for up to MAX_PRIZES prizes and return them as dicts."""
        prizes = []
        print(f"Configure prizes (maximum {MAX_PRIZES}).")
        while len(prizes) < MAX_PRIZES:
            print(f"\n--- Prize #{len(prizes) + 1} ---")
            name = self._ask_name(prizes)
            quantity = self._ask_quantity()
            rule = self._ask_rule()
            allow_duplicate = ask_yes_no(
                "Allow winners of this prize to be drawn again in later prizes? [y/N]: ")
            prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_duplicate,
            })
            if len(prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not ask_yes_no("Add another prize? [y/N]: "):
                break
        return prizes

    @staticmethod
    def _ask_name(existing):
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = ask("Prize name: ")
            if not name:
                print("Prize name must not be empty.")
            elif name in existing_names:
                print("Prize name must be unique.")
            else:
                return name

    @staticmethod
    def _ask_quantity():
        while True:
            text = ask("Number of items (positive integer): ")
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("Please enter a positive integer.")

    @staticmethod
    def _ask_rule():
        print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = ask("Select 1-3: ")
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice][0]
            print("Invalid choice.")

    @staticmethod
    def adjust_order(prizes):
        """Let the user reorder prizes. Returns the (possibly reordered) list."""
        if len(prizes) < 2:
            return list(prizes)
        while True:
            print("Current draw order:")
            for index, prize in enumerate(prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = ask("Enter new order as numbers separated by commas (e.g. 2,1), "
                       "or press Enter to keep: ")
            if not text:
                return list(prizes)
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("Invalid input.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("Each prize number must appear exactly once.")
                continue
            return [prizes[index - 1] for index in order]

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible if any prize allows re-drawing winners."""
        return len(prizes) > 1 and any(prize["allow_duplicate"] for prize in prizes)

    @staticmethod
    def summary(prizes):
        """Return the rule summary text."""
        lines = ["=== Lottery Rule Summary ===", "Prize list:"]
        for index, prize in enumerate(prizes, start=1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | repeat allowed: {repeat}")
        lines.append(f"Total number of prizes: {len(prizes)}")
        lines.append(f"Total number of items: {sum(prize['quantity'] for prize in prizes)}")
        return "\n".join(lines)
