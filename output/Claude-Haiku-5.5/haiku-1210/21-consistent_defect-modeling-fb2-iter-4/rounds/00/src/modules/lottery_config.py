"""Lottery rule configuration: prizes, weighting rules and confirmation."""


class LotteryConfig:
    """Holds the prize configuration and runs the interactive setup."""

    MAX_PRIZES = 5

    WEIGHT_CHOICES = {
        "1": ("equal", "Uniform weighting: every employee has an equal chance"),
        "2": ("score", "Points-based weighting: probability inversely proportional to participation points"),
        "3": ("tenure", "Tenure-based weighting: probability proportional to length of employment"),
    }

    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self, input_func=None, output_func=None):
        self._input = input_func or input
        self._output = output_func or print
        self._prizes = []
        self._confirmed = False

    # ----- Properties and basic operations -------------------------------

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    @property
    def confirmed(self):
        return self._confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("Prize name must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in self.WEIGHT_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })
        self._confirmed = False

    def move_prize(self, from_index, to_index):
        """Move a prize (0-based indices) to a new position in the draw order."""
        count = len(self._prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("Invalid prize position.")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._confirmed = False

    def clear(self):
        self._prizes = []
        self._confirmed = False

    def get_engine_prizes(self):
        """Prize dictionaries in draw order, as expected by LotteryEngine."""
        return [dict(p) for p in self._prizes]

    def has_repeat_winner_risk(self):
        """A repeat winner is possible when a prize drawn after the first one allows repeats."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def rule_summary(self):
        lines = [
            "=== Lottery Rule Summary ===",
            f"Total prizes: {len(self._prizes)}",
        ]
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weighting: {self.WEIGHT_LABELS[prize['weight_rule']]} | "
                f"Repeat wins: {repeat_text}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: There is a risk of repeated winners. "
                "Employees who won earlier prizes may win again."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    # ----- Interactive configuration -------------------------------------

    def configure(self):
        """Run the interactive configuration. Returns True if the user confirmed."""
        if self._prizes:
            if not self._ask_yes_no("Existing prize configuration found. Keep it? (y/n): "):
                self.clear()

        if not self._prizes:
            self._add_prize_interactive()
        while len(self._prizes) < self.MAX_PRIZES and self._ask_yes_no("Add another prize? (y/n): "):
            self._add_prize_interactive()

        if len(self._prizes) > 1 and self._ask_yes_no("Adjust prize draw order? (y/n): "):
            self._adjust_order()

        self._output(self.rule_summary())
        self._confirmed = self._ask_yes_no("Confirm rules and start the draw? (y/n): ")
        return self._confirmed

    def _add_prize_interactive(self):
        self._output(f"\n--- Prize {len(self._prizes) + 1} ---")
        name = self._ask_prize_name()
        quantity = self._ask_positive_int("Number of items: ")
        weight_rule = self._ask_weight_rule()
        allow = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        self.add_prize(name, quantity, weight_rule, allow)
        self._output(f"Prize '{name}' added.")

    def _ask_prize_name(self):
        while True:
            name = self._ask("Prize name: ")
            if not name:
                self._output("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self._prizes):
                self._output("Prize name already exists. Please use a unique name.")
                continue
            return name

    def _ask_positive_int(self, prompt):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                self._output("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            self._output("Please enter a positive integer.")

    def _ask_weight_rule(self):
        self._output("Select weighting rule:")
        for key, (_, description) in self.WEIGHT_CHOICES.items():
            self._output(f"  {key}. {description}")
        while True:
            choice = self._ask("Choice (1-3): ")
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice][0]
            self._output("Invalid choice. Please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._output("Please enter y or n.")

    def _adjust_order(self):
        while True:
            self._output("Current draw order:")
            for index, prize in enumerate(self._prizes, start=1):
                self._output(f"  {index}. {prize['name']}")
            text = self._ask("Move prize (FROM TO, e.g. '2 1'), or press Enter to finish: ")
            if not text:
                return
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                self._output("Invalid input. Use the format: FROM TO")
                continue
            try:
                self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                self._output(str(exc))

    def _ask(self, prompt):
        return str(self._input(prompt)).strip()
