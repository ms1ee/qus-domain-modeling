"""Lottery rule configuration: prizes, weighting rules, order adjustment and confirmation."""

from modules.lottery_engine import MAX_PRIZES

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": (
        "score",
        "Points-based weighting (probability inversely proportional to participation points)",
    ),
    "3": (
        "tenure",
        "Tenure-based weighting (probability proportional to length of employment; "
        "weight = individual value / total value)",
    ),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


def has_repeat_winner_risk(prizes):
    """Repeated winners are possible when a prize after the first allows repeat wins."""
    return any(prize["allow_duplicate"] for prize in prizes[1:])


class RuleConfigurator:
    """Interactively configures prizes and returns the confirmed rule list."""

    def __init__(self, input_func=input, output=print):
        self._input = input_func
        self._print = output

    def configure(self):
        """Return a list of prize dicts (engine format) once confirmed, or None if cancelled."""
        prizes = []
        self._print("=== Lottery Rule Configuration ===")
        self._print(f"You can configure up to {MAX_PRIZES} prizes.")
        while len(prizes) < MAX_PRIZES:
            prizes.append(self._ask_prize(prizes))
            self._print(f"Prize added. Total prizes: {len(prizes)}/{MAX_PRIZES}")
            if len(prizes) == MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        while True:
            self.print_summary(prizes)
            choice = self._ask(
                "Enter 'o' to adjust prize order, 'c' to confirm and start the draw, "
                "'x' to cancel: "
            ).strip().lower()
            if choice == "c":
                return prizes
            if choice == "o":
                self._adjust_order(prizes)
            elif choice == "x":
                return None
            else:
                self._print("Invalid choice. Please enter o, c or x.")

    def print_summary(self, prizes):
        self._print("")
        self._print("=== Rule Summary ===")
        self._print(f"Total prizes: {len(prizes)}")
        self._print("Draw order:")
        for position, prize in enumerate(prizes, start=1):
            repeat_text = "repeat wins allowed" if prize["allow_duplicate"] else "repeat wins not allowed"
            self._print(
                f"  {position}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | {repeat_text}"
            )
        if has_repeat_winner_risk(prizes):
            self._print(
                "WARNING: Repeated winners are possible. An employee may win more than one prize."
            )
        else:
            self._print("No repeated-winner risk detected.")
        self._print("")

    def _ask_prize(self, existing):
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = self._ask("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
            elif name in existing_names:
                self._print("Prize name must be unique. Please enter another name.")
            else:
                break
        quantity = self._ask_positive_int("Number of items: ")
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_weight_rule(self):
        self._print("Weighting rule:")
        for key, (_, description) in WEIGHT_RULE_OPTIONS.items():
            self._print(f"  {key}. {description}")
        while True:
            choice = self._ask("Select weighting rule (1-3): ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                return WEIGHT_RULE_OPTIONS[choice][0]
            self._print("Please enter 1, 2 or 3.")

    def _ask_positive_int(self, prompt):
        while True:
            raw = self._ask(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            self._print("Please enter a positive integer.")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please enter y or n.")

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            self._print("Only one prize; the order cannot be changed.")
            return
        for position, prize in enumerate(prizes, start=1):
            self._print(f"  {position}. {prize['name']}")
        while True:
            raw = self._ask("Enter new order as numbers separated by spaces (e.g. 2 1 3): ").split()
            try:
                order = [int(token) for token in raw]
            except ValueError:
                self._print("Invalid input. Please enter numbers only.")
                continue
            if sorted(order) == list(range(1, len(prizes) + 1)):
                prizes[:] = [prizes[index - 1] for index in order]
                self._print("Prize order updated.")
                return
            self._print(f"Please enter each number from 1 to {len(prizes)} exactly once.")

    def _ask(self, prompt):
        return self._input(prompt)
