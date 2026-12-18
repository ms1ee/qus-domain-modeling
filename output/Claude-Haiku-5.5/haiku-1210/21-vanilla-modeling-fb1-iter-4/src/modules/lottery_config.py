"""Lottery rule configuration: prizes, weight rules, order and confirmation."""

MAX_PRIZES = 5

WEIGHT_RULES = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

_MENU_TO_RULE = {"1": "equal", "2": "score", "3": "tenure"}


class PrizeConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class LotteryConfigurator:
    """Holds the prize configuration and runs the interactive configuration dialog."""

    max_prizes = MAX_PRIZES

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    # ------------------------------------------------------------ configuration
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating all of its fields."""
        if len(self.prizes) >= MAX_PRIZES:
            raise PrizeConfigError(f"A maximum of {MAX_PRIZES} prizes can be configured.")

        name = (name or "").strip()
        if not name:
            raise PrizeConfigError("Prize name cannot be empty.")
        if any(prize["name"].casefold() == name.casefold() for prize in self.prizes):
            raise PrizeConfigError(f"Prize name '{name}' already exists. Names must be unique.")

        try:
            quantity_value = int(str(quantity).strip())
        except ValueError as exc:
            raise PrizeConfigError("Number of items must be a positive integer.") from exc
        if quantity_value <= 0:
            raise PrizeConfigError("Number of items must be a positive integer.")

        if weight_rule not in WEIGHT_RULES:
            raise PrizeConfigError("Weight rule must be one of: equal, score, tenure.")

        self.prizes.append({
            "name": name,
            "quantity": quantity_value,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def reorder(self, order):
        """Reorder prizes. `order` is a list of 1-based indices forming a permutation."""
        if len(order) != len(self.prizes) or sorted(order) != list(range(1, len(self.prizes) + 1)):
            raise PrizeConfigError("Invalid order: provide each prize number exactly once.")
        self.prizes = [self.prizes[index - 1] for index in order]

    def has_repeat_winner_risk(self):
        """True if any prize allows repeated wins, meaning an employee may win more than once."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    def to_engine_prizes(self):
        """Return prizes in the format expected by LotteryEngine (list order = draw order)."""
        return [dict(prize) for prize in self.prizes]

    def format_summary(self):
        """Return the rule summary text."""
        lines = ["=== Lottery Rule Summary ===", "Prize list (draw order):"]
        for index, prize in enumerate(self.prizes, 1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_RULES[prize['weight_rule']]} | repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible because at least one prize allows repeat wins."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    # --------------------------------------------------------------- dialog
    def run_interactive(self):
        """Run the interactive configuration. Returns True if the user confirmed the draw."""
        self.prizes = []
        self.confirmed = False
        print("\n=== Lottery Rule Configuration ===")

        while True:
            if len(self.prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if self.prizes and not self._ask_yes_no("Add another prize?", default=False):
                break
            self._add_prize_interactive()

        if len(self.prizes) > 1 and self._ask_yes_no("Adjust the prize draw order?", default=False):
            self._reorder_interactive()

        print()
        print(self.format_summary())
        print()
        self.confirmed = self._ask_yes_no("Confirm the rules and start the draw?", default=False)
        if not self.confirmed:
            print("Draw not confirmed.")
        return self.confirmed

    def _add_prize_interactive(self):
        while True:
            name = input("Prize name: ").strip()
            quantity = input("Number of items (positive integer): ").strip()
            print("Weight rule:")
            print("  1. Uniform weighting")
            print("  2. Points-based weighting")
            print("  3. Tenure-based weighting")
            choice = input("Choose weight rule (1/2/3): ").strip()
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?", default=False)
            try:
                if choice not in _MENU_TO_RULE:
                    raise PrizeConfigError("Please choose 1, 2 or 3.")
                self.add_prize(name, quantity, _MENU_TO_RULE[choice], allow_duplicate)
            except PrizeConfigError as exc:
                print(f"Invalid input: {exc} Please try again.")
                continue
            print(f"Prize '{name.strip()}' added.")
            return

    def _reorder_interactive(self):
        for index, prize in enumerate(self.prizes, 1):
            print(f"  {index}. {prize['name']}")
        while True:
            raw = input("Enter the new order as numbers separated by spaces (e.g. 2 1 3): ").strip()
            try:
                order = [int(token) for token in raw.split()]
                self.reorder(order)
            except (ValueError, PrizeConfigError) as exc:
                print(f"Invalid order: {exc} Please try again.")
                continue
            print("Draw order updated.")
            return

    @staticmethod
    def _ask_yes_no(question, default=False):
        suffix = "[Y/n]" if default else "[y/N]"
        while True:
            answer = input(f"{question} {suffix}: ").strip().lower()
            if not answer:
                return default
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")
