"""Interactive configuration of lottery prizes and rules."""


MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}

WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_OPTIONS.values()}


class RuleConfigurator:
    """Collects prize configuration from the user and returns the confirmed prize list."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self):
        """Return a list of prize dictionaries, or None if the user does not confirm."""
        self._output("\n--- Lottery Rule Configuration (maximum 5 prizes) ---")
        prizes = []
        while len(prizes) < MAX_PRIZES:
            prizes.append(self._read_prize(len(prizes) + 1, prizes))
            if len(prizes) >= MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break

        prizes = self._adjust_order(prizes)
        self.show_summary(prizes)
        if not self._ask_yes_no("Confirm the rules and start the draw?", default=False):
            return None
        return prizes

    @staticmethod
    def repeat_winner_risk(prizes):
        """Repeated winners are possible when more than one prize exists and any prize allows repeats."""
        return len(prizes) > 1 and any(prize["allow_duplicate"] for prize in prizes)

    def show_summary(self, prizes):
        self._output("\n--- Rule Summary ---")
        for index, prize in enumerate(prizes, start=1):
            self._output(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeated wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        self._output(f"Total number of prizes: {len(prizes)}")
        if self.repeat_winner_risk(prizes):
            self._output(
                "WARNING: Repeated winners are possible, because at least one prize allows "
                "previous winners to be drawn again."
            )
        else:
            self._output("No risk of repeated winners detected.")

    # ------------------------------------------------------------------ helpers
    def _read_prize(self, index, existing):
        existing_names = {prize["name"] for prize in existing}

        while True:
            name = self._input(f"Prize {index} name: ").strip()
            if not name:
                self._output("Prize name cannot be empty.")
            elif name in existing_names:
                self._output("Prize name must be unique.")
            else:
                break

        while True:
            text = self._input("Number of items (positive integer): ").strip()
            try:
                quantity = int(text)
            except ValueError:
                self._output("Please enter a positive integer.")
                continue
            if quantity <= 0:
                self._output("Please enter a positive integer.")
                continue
            break

        self._output("Weight calculation rule:")
        for key, (_, label) in WEIGHT_OPTIONS.items():
            self._output(f"  {key}. {label}")
        while True:
            choice = self._input("Select weight rule (1-3): ").strip()
            if choice in WEIGHT_OPTIONS:
                weight_rule = WEIGHT_OPTIONS[choice][0]
                break
            self._output("Invalid choice, please select 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no(
            "Allow previous winners to win this prize again? (y/n)", default=False
        )

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            return prizes
        if not self._ask_yes_no("Adjust the draw order? (y/n)", default=False):
            return prizes

        while True:
            self._output("Current draw order:")
            for index, prize in enumerate(prizes, start=1):
                self._output(f"  {index}. {prize['name']}")
            text = self._input("Enter the new order as numbers separated by commas (e.g. 2,1,3): ").strip()
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._output("Invalid input, please enter numbers only.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._output(f"Please enter each number from 1 to {len(prizes)} exactly once.")
                continue
            return [prizes[number - 1] for number in order]

    def _ask_yes_no(self, question, default=False):
        suffix = "[Y/n]" if default else "[y/N]"
        while True:
            answer = self._input(f"{question} {suffix}: ").strip().lower()
            if answer == "":
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._output("Please answer y or n.")
