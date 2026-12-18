"""Interactive lottery rule configuration (prizes, weight rules, repeat policy)."""


WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "uniform weighting",
    "score": "points-based weighting",
    "tenure": "tenure-based weighting",
}

MAX_PRIZES = 5


class RuleConfigurator:
    """Collects prize configuration from the user and produces prize dicts."""

    def __init__(self, input_func=None):
        self._input = input_func or input

    def _ask(self, prompt):
        return self._input(prompt).strip()

    # -------------------------------------------------------------- main flow
    def configure(self):
        """Interactive configuration. Returns the confirmed list of prize dicts,
        or None if the user cancels."""
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print("Weight rules:")
        print("  1. Uniform weighting: every employee has an equal chance")
        print("  2. Points-based weighting: probability proportional to participation points")
        print("  3. Tenure-based weighting: probability proportional to length of employment")
        print("  Individual weight = individual metric value / total metric value")
        while True:
            print("\nOptions: [a] add prize  [r] reorder  [d] delete prize  [s] summary & confirm  [q] quit")
            command = self._ask("Select: ").lower()
            if command == "a":
                if len(prizes) >= MAX_PRIZES:
                    print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
                    continue
                prizes.append(self._read_prize(prizes))
            elif command == "r":
                prizes = self._reorder(prizes)
            elif command == "d":
                prizes = self._delete(prizes)
            elif command == "s":
                if not prizes:
                    print("Please add at least one prize first.")
                    continue
                print(self.summarize(prizes))
                answer = self._ask("Confirm and start the draw? [y/n]: ").lower()
                if answer in ("y", "yes"):
                    return prizes
            elif command == "q":
                return None
            else:
                print("Invalid option.")

    # ----------------------------------------------------------- sub-steps
    def _read_prize(self, existing):
        name = ""
        while True:
            name = self._ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"].lower() == name.lower() for p in existing):
                print("Prize name must be unique.")
                continue
            break

        quantity = None
        while quantity is None:
            raw = self._ask("Number of items (positive integer): ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
            else:
                print("Please enter a positive integer.")

        weight = None
        while weight is None:
            print("Weight rule: 1. uniform  2. points-based  3. tenure-based")
            raw = self._ask("Select weight rule [1-3]: ")
            weight = WEIGHT_CHOICES.get(raw)
            if weight is None:
                print("Invalid choice.")

        allow = None
        while allow is None:
            raw = self._ask("Allow repeated wins for this prize? [y/n]: ").lower()
            if raw in ("y", "yes"):
                allow = True
            elif raw in ("n", "no"):
                allow = False
            else:
                print("Please answer y or n.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight,
            "allow_duplicate": allow,
        }
        print(f"Prize '{name}' added.")
        return prize

    def _reorder(self, prizes):
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return prizes
        print("Current draw order:")
        for index, prize in enumerate(prizes, 1):
            print(f"  {index}. {prize['name']}")
        raw = self._ask(f"Enter new order as numbers 1-{len(prizes)} separated by spaces: ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Invalid order.")
            return prizes
        if sorted(order) != list(range(1, len(prizes) + 1)):
            print("Invalid order: each prize number must appear exactly once.")
            return prizes
        return [prizes[i - 1] for i in order]

    def _delete(self, prizes):
        if not prizes:
            print("No prizes to delete.")
            return prizes
        for index, prize in enumerate(prizes, 1):
            print(f"  {index}. {prize['name']}")
        raw = self._ask("Enter the number of the prize to delete: ")
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            print("Invalid number.")
            return prizes
        removed = prizes.pop(int(raw) - 1)
        print(f"Prize '{removed['name']}' deleted.")
        return prizes

    # ------------------------------------------------------------- summary
    @staticmethod
    def has_repeat_winner_risk(prizes):
        """Repeated winners are possible when a later prize allows repeat wins."""
        return any(p["allow_duplicate"] for p in prizes[1:])

    def summarize(self, prizes):
        lines = [
            "=== Rule Summary ===",
            f"Total number of prizes: {len(prizes)}",
            "Prize list (draw order):",
        ]
        for index, prize in enumerate(prizes, 1):
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        if self.has_repeat_winner_risk(prizes):
            lines.append(
                "WARNING: There is a risk of repeated winners. Some prizes allow employees "
                "who already won to be drawn again."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)
