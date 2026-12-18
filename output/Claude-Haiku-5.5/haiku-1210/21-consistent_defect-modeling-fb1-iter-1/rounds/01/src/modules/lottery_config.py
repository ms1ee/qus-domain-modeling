"""Interactive lottery rule configuration."""


class LotteryConfigurator:
    """Collects prize configuration from the user."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting"),
        "2": ("score", "Points-based weighting"),
        "3": ("tenure", "Tenure-based weighting"),
    }

    def configure(self):
        """Run the configuration dialog.

        Returns the list of prize dicts (keys: name, quantity, weight_rule, allow_duplicate)
        once the user confirms, otherwise None.
        """
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        print("  1) Uniform weighting: every employee has an equal chance.")
        print("  2) Points-based weighting: probability is inversely proportional to participation points.")
        print("  3) Tenure-based weighting: probability is proportional to length of employment.")
        print("     (individual weight = individual metric value / total metric value)")

        while True:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        while True:
            self._show_summary(prizes)
            choice = input(
                "Enter 'c' to confirm and start the draw, 'r' to reorder prizes, 'q' to cancel: "
            ).strip().lower()
            if choice == "c":
                return prizes
            if choice == "r":
                prizes = self._reorder(prizes)
            elif choice == "q":
                print("Configuration cancelled.")
                return None
            else:
                print("Invalid choice. Please enter c, r or q.")

    def _ask_prize(self, existing):
        index = len(existing) + 1
        print(f"\n-- Prize {index} --")

        while True:
            name = input("Prize name (must be unique): ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in existing):
                print("A prize with this name already exists.")
                continue
            break

        while True:
            raw = input("Number of items (positive integer): ").strip()
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")

        print("Weight calculation rule:")
        for key, (_, label) in self.WEIGHT_OPTIONS.items():
            print(f"  {key}) {label}")
        while True:
            choice = input("Choose 1, 2 or 3: ").strip()
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice][0]
                break
            print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _label_of(self, rule):
        for _, (key, label) in self.WEIGHT_OPTIONS.items():
            if key == rule:
                return label
        return rule

    def _show_summary(self, prizes):
        print("\n=== Rule Summary ===")
        for i, prize in enumerate(prizes, start=1):
            print(
                f"{i}. {prize['name']} | quantity: {prize['quantity']} | "
                f"{self._label_of(prize['weight_rule'])} | "
                f"repeated wins: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        if any(p["allow_duplicate"] for p in prizes):
            print("WARNING: There is a risk of repeated winners. Some prizes allow the same employee "
                  "to win more than once.")
        else:
            print("No risk of repeated winners.")

    def _reorder(self, prizes):
        raw = input(f"Enter the new prize order as numbers separated by commas (1-{len(prizes)}): ")
        try:
            order = [int(x.strip()) for x in raw.split(",") if x.strip()]
        except ValueError:
            print("Invalid order input.")
            return prizes
        if sorted(order) != list(range(1, len(prizes) + 1)):
            print("Invalid order input. Each prize number must appear exactly once.")
            return prizes
        return [prizes[i - 1] for i in order]
