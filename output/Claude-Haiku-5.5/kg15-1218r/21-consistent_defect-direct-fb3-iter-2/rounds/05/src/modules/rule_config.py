"""Interactive lottery rule configuration."""


class RuleConfig:
    """Lets the user configure up to 5 prizes and confirm them."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
        "2": ("score", "Points-based weighting (probability inversely proportional to points)"),
        "3": ("tenure", "Tenure-based weighting (probability proportional to months employed)"),
    }

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    def _ask(self, prompt):
        try:
            return self._input(prompt).strip()
        except EOFError:
            return "0"

    def configure(self):
        """Run the configuration loop.

        Returns the confirmed list of prize dicts, or None if cancelled.
        """
        prizes = []
        while True:
            self._print("\n=== Lottery Rule Configuration ===")
            self._print(f"Current prizes: {len(prizes)}/{self.MAX_PRIZES}")
            self._print("1. Add prize")
            self._print("2. Change prize order")
            self._print("3. Remove prize")
            self._print("4. Finish and review rules")
            self._print("0. Cancel")
            choice = self._ask("Select an option: ")

            if choice == "1":
                if len(prizes) >= self.MAX_PRIZES:
                    self._print(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
                else:
                    prizes.append(self._input_prize(prizes))
            elif choice == "2":
                self._reorder(prizes)
            elif choice == "3":
                self._remove(prizes)
            elif choice == "4":
                if not prizes:
                    self._print("At least one prize must be configured.")
                    continue
                self._print("\n" + self.summary_text(prizes))
                if self.has_repeat_risk(prizes):
                    self._print(
                        "WARNING: Repeated winners are possible. Some prizes allow an employee "
                        "who has already won to be drawn again."
                    )
                if self._ask("Confirm and start the draw? (y/n): ").lower() in ("y", "yes"):
                    return prizes
            elif choice == "0":
                return None
            else:
                self._print("Invalid option, please try again.")

    def _input_prize(self, prizes):
        existing = {p["name"] for p in prizes}
        while True:
            name = self._ask("Prize name: ")
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing:
                self._print("Prize name must be unique.")
            else:
                break

        while True:
            qty_text = self._ask("Number of items (positive integer): ")
            try:
                quantity = int(qty_text)
                if quantity > 0:
                    break
            except ValueError:
                pass
            self._print("Please enter a positive integer.")

        self._print("Weight calculation rule:")
        for key, (_, label) in self.WEIGHT_OPTIONS.items():
            self._print(f"  {key}. {label}")
        while True:
            choice = self._ask("Select weight rule (1/2/3): ")
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice][0]
                break
            self._print("Invalid choice.")

        while True:
            dup = self._ask("Allow repeated wins for this prize? (y/n): ").lower()
            if dup in ("y", "yes", "n", "no"):
                allow_duplicate = dup in ("y", "yes")
                break
            self._print("Please answer y or n.")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        if len(prizes) < 2:
            self._print("At least two prizes are needed to change the order.")
            return
        self._print_prizes(prizes)
        raw = self._ask("Enter new order as numbers separated by spaces (e.g. 2 1 3): ").split()
        try:
            order = [int(x) for x in raw]
            if sorted(order) != list(range(1, len(prizes) + 1)):
                raise ValueError
        except ValueError:
            self._print("Invalid order. Each prize number must appear exactly once.")
            return
        prizes[:] = [prizes[i - 1] for i in order]
        self._print("Prize order updated.")

    def _remove(self, prizes):
        if not prizes:
            self._print("No prizes to remove.")
            return
        self._print_prizes(prizes)
        try:
            index = int(self._ask("Enter prize number to remove: "))
            if not 1 <= index <= len(prizes):
                raise ValueError
        except ValueError:
            self._print("Invalid prize number.")
            return
        removed = prizes.pop(index - 1)
        self._print(f"Removed prize: {removed['name']}")

    def _print_prizes(self, prizes):
        for idx, prize in enumerate(prizes, start=1):
            self._print(f"  {idx}. {prize['name']}")

    def summary_text(self, prizes):
        """Return the rule summary text (prize list and total count)."""
        lines = ["=== Rule Summary ===", f"Total prizes: {len(prizes)}"]
        for idx, prize in enumerate(prizes, start=1):
            label = self.WEIGHT_OPTIONS.get(
                next((k for k, v in self.WEIGHT_OPTIONS.items() if v[0] == prize["weight_rule"]), "1"),
                ("", prize["weight_rule"]),
            )[1]
            lines.append(
                f"{idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {label} | repeated wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        return "\n".join(lines)

    @staticmethod
    def has_repeat_risk(prizes):
        """True if a later prize allows employees who already won to win again."""
        return any(prize["allow_duplicate"] for idx, prize in enumerate(prizes) if idx > 0)
