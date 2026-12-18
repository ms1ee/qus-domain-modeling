"""Interactive lottery rule configuration."""

from utils.console import ask, ask_int, ask_yes_no, format_table

MAX_PRIZES = 5
WEIGHT_OPTIONS = [
    ("equal", "Uniform weighting (every employee has an equal chance)"),
    ("score", "Points-based weighting (probability proportional to participation points)"),
    ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
]


class LotteryConfigurator:
    """Guides the user through prize configuration and confirmation."""

    def configure(self, employee_count):
        """Run the configuration dialog.

        Returns a dict with keys:
            prizes        - list of prize dicts (name, quantity, weight_rule, allow_duplicate, order)
            total_prizes  - number of prizes
            repeat_risk   - True if repeated winners are possible
            confirmed     - True once the user confirms
        or None if the user cancels.
        """
        print("\n== Lottery Rule Configuration ==")
        print("Weighting rules:")
        for index, (_, label) in enumerate(WEIGHT_OPTIONS, start=1):
            print(f"  {index}. {label}")
        print(f"Employees loaded: {employee_count}")

        prizes = []
        while len(prizes) < MAX_PRIZES:
            print(f"\nConfiguring prize #{len(prizes) + 1} (maximum {MAX_PRIZES}).")
            prizes.append(self._input_prize(prizes))
            if len(prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize? (y/n): "):
                break

        prizes = self._assign_order(prizes)

        while True:
            self.show_summary(prizes)
            if ask_yes_no("Adjust prize order? (y/n): "):
                prizes = self._assign_order(self._reorder(prizes))
                continue
            break

        if not ask_yes_no("Confirm rules and start the draw? (y/n): "):
            print("Lottery configuration cancelled.")
            return None

        return {
            "prizes": prizes,
            "total_prizes": len(prizes),
            "repeat_risk": self.has_repeat_risk(prizes),
            "confirmed": True,
        }

    def _input_prize(self, existing):
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                print("Prize name must be unique. Please choose another name.")
                continue
            break

        quantity = ask_int("Number of items (positive integer): ", minimum=1)

        for index, (_, label) in enumerate(WEIGHT_OPTIONS, start=1):
            print(f"  {index}. {label}")
        choice = ask_int("Choose weight rule (1-3): ", minimum=1, maximum=len(WEIGHT_OPTIONS))
        weight_rule = WEIGHT_OPTIONS[choice - 1][0]

        allow_duplicate = ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "order": 0,
        }

    def _assign_order(self, prizes):
        for index, prize in enumerate(prizes, start=1):
            prize["order"] = index
        return prizes

    def _reorder(self, prizes):
        while True:
            raw = ask(f"Enter new order as numbers separated by commas (1-{len(prizes)}, e.g. 2,1): ")
            try:
                indices = [int(item) for item in raw.replace(" ", "").split(",") if item]
            except ValueError:
                print("Invalid input. Use numbers separated by commas.")
                continue
            if sorted(indices) == list(range(1, len(prizes) + 1)):
                return [prizes[i - 1] for i in indices]
            print("Invalid order. Each prize number must appear exactly once.")

    def has_repeat_risk(self, prizes):
        """Repeated winners are possible when a later prize allows repeat wins."""
        return any(prize["allow_duplicate"] for prize in prizes[1:])

    def show_summary(self, prizes):
        print("\n== Rule Summary ==")
        labels = {key: label for key, label in WEIGHT_OPTIONS}
        rows = [
            [
                prize["order"],
                prize["name"],
                prize["quantity"],
                labels[prize["weight_rule"]].split(" (")[0],
                "Yes" if prize["allow_duplicate"] else "No",
            ]
            for prize in prizes
        ]
        print(format_table(["Order", "Prize", "Quantity", "Weighting", "Repeat Allowed"], rows))
        print(f"Total prizes: {len(prizes)}")
        if self.has_repeat_risk(prizes):
            print("WARNING: Repeated winners are possible. Employees who already won a prize "
                  "may win again in later prizes that allow repeat wins.")
        else:
            print("No risk of repeated winners.")
