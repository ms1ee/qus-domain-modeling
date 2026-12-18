"""Lottery rule configuration: prizes, weighting rules and order."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfig:
    """Stores the ordered list of prizes for a lottery."""

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------ mutations
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError(f"Unknown weight rule: {weight_rule}")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def remove_prize(self, index):
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize number.")
        return self.prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one position to another (0-based indexes)."""
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("Invalid prize position.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def clear(self):
        self.prizes = []

    def get_prizes(self):
        return [dict(p) for p in self.prizes]

    # --------------------------------------------------------------- queries
    def has_repeat_risk(self):
        """A repeat winner is possible when a non-final prize allows duplicates."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def summary_lines(self):
        lines = ["Lottery rule summary:", ""]
        if not self.prizes:
            lines.append("  No prizes configured.")
            return lines
        for idx, prize in enumerate(self.prizes, start=1):
            dup = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {dup}"
            )
        lines.append("")
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. A winner of a prize that "
                "allows repeat wins may also win a later prize."
            )
        return lines

    def print_summary(self):
        for line in self.summary_lines():
            print(line)

    # ----------------------------------------------------- interactive setup
    def interactive_setup(self, input_func=input, output=print):
        """Interactively configure prizes and their order."""
        output("")
        output("=== Lottery Rule Configuration ===")
        while len(self.prizes) < MAX_PRIZES:
            self._add_prize_interactive(input_func, output)
            if len(self.prizes) >= MAX_PRIZES:
                output(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): ", input_func):
                break

        if len(self.prizes) > 1 and self._ask_yes_no(
            "Adjust prize order? (y/n): ", input_func
        ):
            self._reorder_interactive(input_func, output)

        output("")
        for line in self.summary_lines():
            output(line)
        return self.get_prizes()

    def _add_prize_interactive(self, input_func, output):
        while True:
            name = input_func("Prize name (must be unique): ").strip()
            quantity_text = input_func("Number of items (positive integer): ").strip()
            output("Weight calculation rule:")
            output("  1. Uniform weighting (every employee has equal chance)")
            output("  2. Points-based weighting (proportional to participation points)")
            output("  3. Tenure-based weighting (proportional to length of employment)")
            rule_text = input_func("Select rule (1/2/3): ").strip()
            allow_dup = self._ask_yes_no(
                "Allow repeated wins for this prize? (y/n): ", input_func
            )
            try:
                if not quantity_text.isdigit():
                    raise ValueError("Number of items must be a positive integer.")
                if rule_text not in WEIGHT_RULE_CHOICES:
                    raise ValueError("Invalid weight rule selection.")
                self.add_prize(
                    name,
                    int(quantity_text),
                    WEIGHT_RULE_CHOICES[rule_text],
                    allow_dup,
                )
                output(f"Prize '{name}' added.")
                return
            except ValueError as exc:
                output(f"Error: {exc} Please re-enter this prize.")

    def _reorder_interactive(self, input_func, output):
        while True:
            output("Current prize order:")
            for idx, prize in enumerate(self.prizes, start=1):
                output(f"  {idx}. {prize['name']}")
            text = input_func(
                "Enter 'from to' positions to move a prize, or press Enter to finish: "
            ).strip()
            if not text:
                return
            parts = text.split()
            try:
                if len(parts) != 2 or not all(p.isdigit() for p in parts):
                    raise ValueError("Please enter two numbers, e.g. '2 1'.")
                self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                output(f"Error: {exc}")

    @staticmethod
    def _ask_yes_no(prompt, input_func):
        while True:
            answer = input_func(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
