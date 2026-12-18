"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to months employed)"),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform",
    "score": "Points-based (inverse)",
    "tenure": "Tenure-based",
}


class LotteryRuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self):
        """Run the configuration dialog.

        Returns the list of prize dicts, or None if the user cancels.
        """
        prizes: list = []
        while len(prizes) < MAX_PRIZES:
            prizes.append(self._add_prize([p["name"] for p in prizes]))
            if len(prizes) >= MAX_PRIZES:
                self._output(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        prizes = self.adjust_order(prizes)
        self.show_summary(prizes)

        if self.has_repeat_risk(prizes):
            self._output("WARNING: Repeated winners are possible under the current rules "
                         "(some prizes allow repeated wins across prizes).")

        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            self._output("Lottery configuration cancelled.")
            return None
        return prizes

    # ------------------------------------------------------------ prize input
    def _add_prize(self, existing_names: list) -> dict:
        self._output(f"\n--- Configure prize #{len(existing_names) + 1} ---")
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._output("Prize name cannot be empty.")
            elif name in existing_names:
                self._output("Prize name must be unique.")
            else:
                break

        quantity = self._read_positive_int("Number of items (positive integer): ")

        self._output("Weight calculation rule:")
        for key, (_, description) in WEIGHT_RULE_OPTIONS.items():
            self._output(f"  {key}. {description}")
        while True:
            choice = self._input("Select rule (1/2/3): ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                weight_rule = WEIGHT_RULE_OPTIONS[choice][0]
                break
            self._output("Invalid choice, please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    # ------------------------------------------------------------ order/summary
    def adjust_order(self, prizes: list) -> list:
        """Let the user change the prize order before drawing."""
        prizes = list(prizes)
        while True:
            self._output("\nCurrent prize order:")
            for idx, prize in enumerate(prizes, 1):
                self._output(f"  {idx}. {prize['name']}")
            command = self._input(
                "Enter 'u N' to move prize N up, 'd N' to move down, or press Enter to keep: "
            ).strip().lower()
            if not command:
                return prizes
            parts = command.split()
            if len(parts) != 2 or parts[0] not in ("u", "d") or not parts[1].isdigit():
                self._output("Invalid command.")
                continue
            pos = int(parts[1]) - 1
            if not 0 <= pos < len(prizes):
                self._output("Prize number out of range.")
                continue
            target = pos - 1 if parts[0] == "u" else pos + 1
            if 0 <= target < len(prizes):
                prizes[pos], prizes[target] = prizes[target], prizes[pos]

    def show_summary(self, prizes: list) -> None:
        self._output("\n========== Rule Summary ==========")
        for idx, prize in enumerate(prizes, 1):
            self._output(
                f"  {idx}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS.get(prize['weight_rule'], prize['weight_rule'])} | "
                f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        self._output(f"Total number of prizes: {len(prizes)}")

    @staticmethod
    def has_repeat_risk(prizes: list) -> bool:
        """Repeated winners are possible if multiple prizes exist and any allows repeats."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    # ---------------------------------------------------------------- helpers
    def _read_positive_int(self, prompt: str) -> int:
        while True:
            text = self._input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._output("Please enter a positive integer.")

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._output("Please enter y or n.")
