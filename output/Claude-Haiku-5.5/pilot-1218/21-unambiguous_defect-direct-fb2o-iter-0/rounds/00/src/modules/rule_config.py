"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}


def ask_yes_no(prompt):
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please answer 'y' or 'n'.")


class RuleConfigurator:
    """Collects prize definitions and validates the resulting rule set."""

    def configure(self):
        """Interactively configure up to MAX_PRIZES prizes. Returns a list of prize dicts."""
        prizes = []
        while len(prizes) < MAX_PRIZES:
            print(f"\n-- Prize #{len(prizes) + 1} (maximum {MAX_PRIZES}) --")
            prizes.append(self._ask_prize([p["name"] for p in prizes]))
            if len(prizes) == MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize?"):
                break
        return prizes

    def _ask_prize(self, existing_names):
        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique. Please enter another name.")
                continue
            break

        while True:
            raw = input("Number of items (positive integer): ").strip()
            if raw.isdecimal() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")

        print("Weight calculation rule:")
        for key, (_, label) in WEIGHT_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("Select weight rule [1-3]: ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice][0]
                break
            print("Invalid choice.")

        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def reorder(self, prizes):
        """Let the user change the drawing order. Returns the (possibly) reordered list."""
        while True:
            print("Current prize order:")
            for index, prize in enumerate(prizes, start=1):
                print(f"  {index}. {prize['name']}")
            raw = input("Enter new order as numbers separated by spaces (e.g. 2 1 3), "
                        "or press Enter to keep: ").strip()
            if not raw:
                return prizes
            try:
                order = [int(token) for token in raw.split()]
            except ValueError:
                print("Invalid input. Use numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("Invalid order. Each prize number must appear exactly once.")
                continue
            return [prizes[index - 1] for index in order]

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible when a prize allows repeats and a later prize exists."""
        return any(prize["allow_duplicate"] for prize in prizes[:-1])

    def summary(self, prizes):
        """Rule summary text including repeat-winner risk warning."""
        label_map = {rule: label for rule, label in WEIGHT_CHOICES.values()}
        lines = ["=== Rule Summary ==="]
        for index, prize in enumerate(prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {label_map[prize['weight_rule']]} | repeated wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            lines.append("WARNING: Repeated winners are possible. Winners of a prize that allows "
                         "repeats may win again in later prizes.")
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)
