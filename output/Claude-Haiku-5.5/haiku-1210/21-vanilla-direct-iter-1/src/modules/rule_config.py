from utils.formatting import format_table


WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}

WEIGHT_LABELS = {
    "equal": "Uniform",
    "score": "Points",
    "tenure": "Tenure",
}


class RuleConfigurator:
    MAX_PRIZES = 5

    def __init__(self, input_func=input):
        self._input = input_func

    def configure(self):
        """Interactively configure prizes. Returns a list of prize dicts, or None if cancelled."""
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print(f"You can configure up to {self.MAX_PRIZES} prizes.")
        while True:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        self._adjust_order(prizes)
        self.show_summary(prizes)
        if not self._ask_yes_no("Confirm the rules and start the draw?"):
            return None
        return prizes

    # ----------------------------------------------------------- prize input
    def _ask_prize(self, existing):
        print(f"\n-- Prize {len(existing) + 1} --")
        name = self._ask_name(existing)
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_name(self, existing):
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"].lower() == name.lower() for p in existing):
                print("A prize with this name already exists. Please use a unique name.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._input("Number of items (positive integer): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value <= 0:
                print("The number of items must be a positive integer.")
                continue
            return value

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        for key, (_, description) in WEIGHT_OPTIONS.items():
            print(f"  {key}. {description}")
        while True:
            choice = self._input("Select rule (1-3): ").strip()
            if choice in WEIGHT_OPTIONS:
                return WEIGHT_OPTIONS[choice][0]
            print("Invalid choice. Please enter 1, 2 or 3.")

    def _ask_yes_no(self, question):
        while True:
            answer = self._input(f"{question} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    # --------------------------------------------------------- order handling
    def _print_order(self, prizes):
        rows = [
            [i, p["name"], p["quantity"], WEIGHT_LABELS[p["weight_rule"]],
             "Yes" if p["allow_duplicate"] else "No"]
            for i, p in enumerate(prizes, start=1)
        ]
        print(format_table(["Order", "Prize", "Quantity", "Weight Rule", "Repeat Allowed"], rows))

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            return
        while True:
            print("\nCurrent draw order:")
            self._print_order(prizes)
            text = self._input(
                "Enter new order as numbers separated by commas (e.g. 2,1,3), or press Enter to finish: "
            ).strip()
            if not text:
                return
            try:
                order = [int(x.strip()) for x in text.replace("，", ",").split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print(f"Invalid order. Please use each number from 1 to {len(prizes)} exactly once.")
                continue
            prizes[:] = [prizes[i - 1] for i in order]
            print("Draw order updated.")

    # ----------------------------------------------------------- summary
    def show_summary(self, prizes):
        print("\n=== Rule Summary ===")
        self._print_order(prizes)
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of prizes: {len(prizes)}")
        print(f"Total number of items: {total_items}")
        if len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes):
            print("WARNING: Repeated winners are possible. The same employee may win more than one prize.")
        if any(not p["allow_duplicate"] for p in prizes):
            print("Note: Winners of non-repeatable prizes will be removed from the candidate pool for later prizes.")
        print()
