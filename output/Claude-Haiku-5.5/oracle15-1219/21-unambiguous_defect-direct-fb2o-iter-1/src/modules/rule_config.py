"""Lottery rule (prize) configuration."""


class RuleConfigurator:
    """Configures up to 5 prizes with name, quantity, weight rule and repeat policy."""

    MAX_PRIZES = 5

    WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self):
        self._prizes = []

    # ------------------------------------------------------------------
    # Programmatic API
    # ------------------------------------------------------------------
    def get_prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if weight_rule not in self.WEIGHT_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )

    def remove_prize(self, position):
        """Remove the prize at 1-based position."""
        index = self._check_position(position)
        del self._prizes[index]

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another."""
        src = self._check_position(from_position)
        dst = self._check_position(to_position)
        prize = self._prizes.pop(src)
        self._prizes.insert(dst, prize)

    def _check_position(self, position):
        if not isinstance(position, int) or not (1 <= position <= len(self._prizes)):
            raise ValueError(f"Position must be between 1 and {len(self._prizes)}.")
        return position - 1

    def has_duplicate_risk(self):
        """True if a prize allows repeat wins and a later prize exists."""
        if len(self._prizes) < 2:
            return False
        return any(prize["allow_duplicate"] for prize in self._prizes[:-1])

    def summary(self):
        lines = ["---- Lottery Rule Summary ----", "Prize list (draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for idx, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {self.WEIGHT_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        total_items = sum(prize["quantity"] for prize in self._prizes)
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Total number of winners: {total_items}")
        if self.has_duplicate_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Some prizes allow winners to "
                "win again in later prizes."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Interactive configuration
    # ------------------------------------------------------------------
    def interactive_configure(self, input_func=input):
        """Interactively configure prizes. Returns True if at least one prize exists."""
        self._prizes = []
        print(f"You can configure up to {self.MAX_PRIZES} prizes.")
        while len(self._prizes) < self.MAX_PRIZES:
            print(f"-- Prize {len(self._prizes) + 1} --")
            name = self._ask_name(input_func)
            quantity = self._ask_quantity(input_func)
            weight_rule = self._ask_weight_rule(input_func)
            allow_duplicate = self._ask_yes_no(
                "Allow winners of this prize to win again in later prizes? (y/n): ",
                input_func,
            )
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            print(f"Prize '{name}' added.")

            if len(self._prizes) >= self.MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): ", input_func):
                break

        if not self._prizes:
            print("No prizes configured.")
            return False

        if self._ask_yes_no("Adjust prize order? (y/n): ", input_func):
            self._adjust_order(input_func)
        return True

    def _ask_name(self, input_func):
        while True:
            name = input_func("Prize name: ").strip()
            if not name:
                print("Prize name must not be empty.")
                continue
            if any(prize["name"] == name for prize in self._prizes):
                print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _ask_quantity(self, input_func):
        while True:
            text = input_func("Number of items (positive integer): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_weight_rule(self, input_func):
        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        while True:
            choice = input_func("Select weight rule (1/2/3): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                return self.WEIGHT_OPTIONS[choice]
            print("Please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt, input_func):
        while True:
            answer = input_func(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter 'y' or 'n'.")

    def _adjust_order(self, input_func):
        while True:
            print(self.summary())
            text = input_func(
                "Enter 'from to' positions to move a prize (e.g. '2 1'), or press Enter to finish: "
            ).strip()
            if not text:
                break
            parts = text.split()
            if len(parts) != 2:
                print("Please enter two positions separated by a space.")
                continue
            try:
                src, dst = int(parts[0]), int(parts[1])
                self.move_prize(src, dst)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
