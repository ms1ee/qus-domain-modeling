"""Interactive lottery rule configuration."""

from utils.console import ask, ask_int, ask_yes_no


class LotteryConfigurator:
    """Collects prize definitions from the user and confirms them."""

    MAX_PRIZES = 5

    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
        "2": ("score", "Points-based weighting (probability inversely proportional to points)"),
        "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
    }

    WEIGHT_LABELS = {
        "equal": "Uniform",
        "score": "Points-based (inverse)",
        "tenure": "Tenure-based (proportional)",
    }

    def configure(self):
        """Run the configuration dialog.

        Returns the list of confirmed prize dicts (keys: name, quantity,
        weight_rule, allow_duplicate) or None if the user cancelled.
        """
        print("\n=== Lottery Rule Configuration ===")
        print(f"You can configure up to {self.MAX_PRIZES} prizes.")
        print("Weighting rules:")
        for key, (_, description) in self.WEIGHT_OPTIONS.items():
            print(f"  {key}. {description}")
        print("  Individual weight = individual metric value / total metric value.")

        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            if prizes and not ask_yes_no("Add another prize?", default=False):
                break
            prizes.append(self._ask_prize(prizes))

        if not prizes:
            print("No prizes configured.")
            return None

        while True:
            self.print_summary(prizes)
            choice = ask("Enter 'c' to confirm, 'r' to reorder prizes, 'x' to cancel: ").lower()
            if choice == "c":
                print("Rules confirmed.")
                return prizes
            if choice == "r":
                self._reorder(prizes)
            elif choice == "x":
                print("Configuration cancelled.")
                return None
            else:
                print("Invalid choice.")

    def _ask_prize(self, existing):
        existing_names = {p["name"].lower() for p in existing}
        while True:
            name = ask(f"Prize #{len(existing) + 1} name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name.lower() in existing_names:
                print("Prize name must be unique.")
                continue
            break

        quantity = ask_int("Number of items (positive integer): ", minimum=1)

        print("Select weight calculation rule:")
        for key, (_, description) in self.WEIGHT_OPTIONS.items():
            print(f"  {key}. {description}")
        while True:
            choice = ask("Choice (1/2/3): ")
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice][0]
                break
            print("Please enter 1, 2 or 3.")

        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?", default=False)

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        if len(prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        from_pos = ask_int(f"Prize number to move (1-{len(prizes)}): ", minimum=1)
        if from_pos > len(prizes):
            print("Invalid prize number.")
            return
        to_pos = ask_int(f"New position (1-{len(prizes)}): ", minimum=1)
        if to_pos > len(prizes):
            print("Invalid position.")
            return
        prize = prizes.pop(from_pos - 1)
        prizes.insert(to_pos - 1, prize)
        print("Prize order updated.")

    def print_summary(self, prizes):
        print("\n=== Rule Summary ===")
        print(f"{'Order':>5}  {'Prize':<20} {'Qty':>5}  {'Weighting':<28} {'Repeats':<8}")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index:>5}  {prize['name']:<20} {prize['quantity']:>5}  "
                f"{self.WEIGHT_LABELS[prize['weight_rule']]:<28} "
                f"{'Yes' if prize['allow_duplicate'] else 'No':<8}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            print("WARNING: There is a risk of repeated winners, "
                  "because at least one prize allows repeated wins.")
        else:
            print("No risk of repeated winners.")

    @staticmethod
    def has_repeat_risk(prizes):
        return any(p["allow_duplicate"] for p in prizes)
