"""Lottery rule configuration: prizes, ordering, risk check and confirmation."""

MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}
RULE_DESCRIPTIONS = {
    "equal": "uniform weighting (every employee has an equal chance)",
    "score": "points-based weighting (probability proportional to participation points)",
    "tenure": "tenure-based weighting (probability proportional to length of employment)",
}


def ask_yes_no(prompt):
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def _ask_positive_int(prompt):
    while True:
        text = input(prompt).strip()
        try:
            value = int(text)
        except ValueError:
            print("Please enter a positive integer.")
            continue
        if value > 0:
            return value
        print("Please enter a positive integer.")


class LotteryConfigurator:
    """Holds the prize configuration for a lottery.

    Each prize is a dict with keys: name, quantity, weight_rule,
    allow_duplicate, draw_order.
    """

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    # ----------------------------------------------------------- mutations
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name must be unique: '{name}' already exists.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "draw_order": len(self.prizes) + 1,
        })

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based current positions."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("The new order must contain each prize number exactly once.")
        self.prizes = [self.prizes[i - 1] for i in new_order]
        for position, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = position

    def reset(self):
        self.prizes = []
        self.confirmed = False

    # ------------------------------------------------------------- queries
    def build_prize_list(self):
        """Return prizes in draw order as plain dicts for the lottery engine."""
        ordered = sorted(self.prizes, key=lambda p: p["draw_order"])
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in ordered
        ]

    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when a prize (other than the last) allows repeat wins,
        because its winners stay in the candidate pool for later prizes."""
        ordered = sorted(self.prizes, key=lambda p: p["draw_order"])
        return any(p["allow_duplicate"] for p in ordered[:-1])

    def rule_summary(self):
        ordered = sorted(self.prizes, key=lambda p: p["draw_order"])
        lines = [f"Total number of prizes: {len(ordered)}", "Prize list (draw order):"]
        for prize in ordered:
            lines.append(
                f"  {prize['draw_order']}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {RULE_DESCRIPTIONS[prize['weight_rule']]} | "
                f"repeat wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        lines.append(f"Repeat-winner risk: {'YES' if self.has_repeat_winner_risk() else 'NO'}")
        return "\n".join(lines)

    # ----------------------------------------------------- interactive flow
    def configure_interactively(self):
        """Run the console configuration flow. Returns True if the user confirmed."""
        self.reset()
        print("\n=== Lottery Rule Configuration (max 5 prizes) ===")
        while len(self.prizes) < MAX_PRIZES:
            self._ask_prize()
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not ask_yes_no("Add another prize?"):
                break
        if not self.prizes:
            print("No prizes configured.")
            return False
        if len(self.prizes) > 1:
            self._ask_order()
        print("\n=== Rule Summary ===")
        print(self.rule_summary())
        if self.has_repeat_winner_risk():
            print("Warning: some winners may be drawn again in later prizes, "
                  "because repeat wins are allowed for a non-final prize.")
        self.confirmed = ask_yes_no("Confirm the rules and start the draw?")
        return self.confirmed

    def _ask_prize(self):
        while True:
            name = input("Prize name (must be unique): ").strip()
            if name and any(p["name"] == name for p in self.prizes):
                print("This prize name already exists. Please choose another name.")
                continue
            break
        while True:
            try:
                name_check = name
                if not name_check:
                    raise ValueError("Prize name cannot be empty.")
            except ValueError as exc:
                print(exc)
                name = input("Prize name (must be unique): ").strip()
                continue
            break
        quantity = _ask_positive_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        print("  1. Uniform weighting")
        print("  2. Points-based weighting")
        print("  3. Tenure-based weighting")
        while True:
            choice = input("Select 1, 2 or 3: ").strip()
            if choice in RULE_CHOICES:
                weight_rule = RULE_CHOICES[choice]
                break
            print("Please select 1, 2 or 3.")
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _ask_order(self):
        print("\nCurrent prize order:")
        ordered = sorted(self.prizes, key=lambda p: p["draw_order"])
        for position, prize in enumerate(ordered, start=1):
            print(f"  {position}. {prize['name']}")
        if not ask_yes_no("Do you want to adjust the draw order?"):
            return
        while True:
            text = input("Enter the new order as numbers separated by commas (e.g. 2,1,3): ").strip()
            try:
                new_order = [int(x) for x in text.replace(" ", "").split(",") if x]
                self.reorder_from_current_display(new_order)
                print("Draw order updated.")
                return
            except ValueError as exc:
                print(f"Invalid order: {exc}")

    def reorder_from_current_display(self, new_order):
        """Reorder using positions as displayed to the user (sorted by draw order)."""
        ordered = sorted(self.prizes, key=lambda p: p["draw_order"])
        if sorted(new_order) != list(range(1, len(ordered) + 1)):
            raise ValueError("each prize number must appear exactly once.")
        self.prizes = [ordered[i - 1] for i in new_order]
        for position, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = position
