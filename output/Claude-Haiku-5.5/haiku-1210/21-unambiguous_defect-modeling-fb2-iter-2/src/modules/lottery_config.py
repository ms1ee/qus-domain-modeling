"""Interactive lottery rule configuration."""

from utils.table_formatter import format_table

MAX_PRIZES = 5
RULE_CHOICES = {
    "1": ("equal", "uniform weighting"),
    "2": ("score", "points-based weighting"),
    "3": ("tenure", "tenure-based weighting"),
}


def has_repeat_risk(prizes):
    """Repeated winners are possible when there are several prizes and some prize allows repeats."""
    return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)


def build_prize_table(prizes):
    rule_names = {key: label for key, label in RULE_CHOICES.values()}
    rows = []
    for order, prize in enumerate(prizes, start=1):
        rows.append([
            order,
            prize["name"],
            prize["quantity"],
            rule_names.get(prize["weight_rule"], prize["weight_rule"]),
            "Yes" if prize["allow_duplicate"] else "No",
        ])
    return format_table(["Order", "Prize", "Quantity", "Weight Rule", "Repeats Allowed"], rows)


def build_summary(prizes):
    lines = ["=== Lottery Rule Summary ===", build_prize_table(prizes),
             f"Total prizes: {len(prizes)}"]
    if has_repeat_risk(prizes):
        lines.append("WARNING: Repeated winners are possible. The same employee may win more than one prize.")
    else:
        lines.append("No repeated-winner risk detected.")
    return "\n".join(lines)


class LotteryConfigurator:
    """Collects prize configuration from the user and returns the confirmed prize list."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def configure(self):
        """Return the confirmed prize list, or None if the user cancels."""
        self._print("=== Lottery Rule Configuration ===")
        while True:
            self._show_prizes()
            choice = self._ask("[a] add prize  [m] move prize  [r] remove last prize  "
                               "[c] confirm  [q] quit > ").lower()
            if choice == "a":
                self._add_prize()
            elif choice == "m":
                self._move_prize()
            elif choice == "r":
                self._remove_last_prize()
            elif choice == "c":
                if not self._prizes:
                    self._print("At least one prize is required.")
                    continue
                if self._review_and_confirm():
                    return self.prizes
            elif choice == "q":
                return None
            else:
                self._print("Invalid choice.")

    def _ask(self, text):
        return self._input(text).strip()

    def _ask_yes_no(self, text):
        while True:
            answer = self._ask(text).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")

    def _show_prizes(self):
        if not self._prizes:
            self._print("(no prizes configured)")
        else:
            self._print(build_prize_table(self._prizes))

    def _add_prize(self):
        if len(self._prizes) >= MAX_PRIZES:
            self._print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = self._ask_prize_name()
        quantity = self._ask_quantity()
        rule = self._ask_rule()
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        })
        self._print(f"Prize '{name}' added.")

    def _ask_prize_name(self):
        while True:
            name = self._ask("Prize name: ")
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self._prizes):
                self._print("Prize name must be unique.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items (positive integer): ")
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._print("Please enter a positive integer.")

    def _ask_rule(self):
        self._print("Weight rules:")
        self._print("  1. Uniform weighting - every employee has an equal chance")
        self._print("  2. Points-based weighting - probability proportional to participation points")
        self._print("  3. Tenure-based weighting - probability proportional to length of employment")
        while True:
            choice = self._ask("Select weight rule (1/2/3): ")
            if choice in RULE_CHOICES:
                return RULE_CHOICES[choice][0]
            self._print("Please select 1, 2 or 3.")

    def _move_prize(self):
        if len(self._prizes) < 2:
            self._print("At least two prizes are needed to change the order.")
            return
        n = len(self._prizes)
        try:
            source = int(self._ask(f"Move which prize (1-{n})? "))
            target = int(self._ask(f"Move to position (1-{n})? "))
        except ValueError:
            self._print("Please enter integers.")
            return
        if not (1 <= source <= n and 1 <= target <= n):
            self._print("Position out of range.")
            return
        prize = self._prizes.pop(source - 1)
        self._prizes.insert(target - 1, prize)
        self._print("Prize order updated.")

    def _remove_last_prize(self):
        if not self._prizes:
            self._print("No prizes to remove.")
            return
        removed = self._prizes.pop()
        self._print(f"Prize '{removed['name']}' removed.")

    def _review_and_confirm(self):
        self._print(build_summary(self._prizes))
        return self._ask_yes_no("Confirm and start the draw? (y/n): ")
