"""Lottery rule configuration: prizes, validation, summary and reordering."""


WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}


class RuleConfigurator:
    """Manages the list of prizes for a draw."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"A maximum of {self.MAX_PRIZES} prizes is allowed.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if weight_rule not in ("equal", "score", "tenure"):
            raise ValueError("Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return dict(prize)

    def move_prize(self, source_index, target_index):
        """Move a prize from source_index to target_index (0-based)."""
        if not (0 <= source_index < len(self.prizes)) or not (0 <= target_index < len(self.prizes)):
            raise ValueError("Prize position out of range.")
        prize = self.prizes.pop(source_index)
        self.prizes.insert(target_index, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible when several prizes exist and any allows duplicates."""
        return len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes)

    def summary(self):
        lines = ["", "========== Lottery Rule Summary =========="]
        for position, prize in enumerate(self.prizes, 1):
            rule_text = {
                "equal": "Uniform",
                "score": "Points-based",
                "tenure": "Tenure-based",
            }[prize["weight_rule"]]
            duplicate_text = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"{position}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {rule_text} | repeat wins allowed: {duplicate_text}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append("WARNING: Repeated winners are possible, because some prizes allow "
                         "repeated wins and there are multiple prizes.")
        lines.append("==========================================")
        return "\n".join(lines)

    def configure_interactive(self, input_func=input, output_func=print):
        """Interactively configure prizes. Returns a list of prize dicts (may be empty)."""
        self.prizes = []
        output_func("\n--- Prize configuration (maximum 5 prizes) ---")
        while len(self.prizes) < self.MAX_PRIZES:
            if self.prizes:
                more = input_func("Add another prize? (y/n): ").strip().lower()
                if more != "y":
                    break
            self._prompt_prize(input_func, output_func)

        if len(self.prizes) > 1:
            while True:
                self._print_order(output_func)
                choice = input_func(
                    "Adjust prize order: enter 'from to' (e.g. 2 1), or press Enter to finish: "
                ).strip()
                if not choice:
                    break
                parts = choice.split()
                if len(parts) != 2 or not all(part.isdigit() for part in parts):
                    output_func("Invalid input. Please enter two numbers separated by a space.")
                    continue
                try:
                    self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
                except ValueError as error:
                    output_func(f"Error: {error}")
        return [dict(prize) for prize in self.prizes]

    def _print_order(self, output_func):
        output_func("Current prize order:")
        for position, prize in enumerate(self.prizes, 1):
            output_func(f"  {position}. {prize['name']} (quantity: {prize['quantity']})")

    def _prompt_prize(self, input_func, output_func):
        while True:
            name = input_func("Prize name (must be unique): ").strip()
            if not name:
                output_func("Prize name must not be empty.")
            elif any(prize["name"] == name for prize in self.prizes):
                output_func("This prize name already exists.")
            else:
                break

        while True:
            text = input_func("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            output_func("Please enter a positive integer.")

        output_func("Weight calculation rule:")
        for key, (_, description) in WEIGHT_RULE_OPTIONS.items():
            output_func(f"  {key}. {description}")
        while True:
            choice = input_func("Choose 1/2/3: ").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                weight_rule = WEIGHT_RULE_OPTIONS[choice][0]
                break
            output_func("Invalid choice.")

        while True:
            answer = input_func("Allow repeated wins across prizes? (y/n): ").strip().lower()
            if answer in ("y", "n"):
                allow_duplicate = answer == "y"
                break
            output_func("Please enter y or n.")

        self.add_prize(name, quantity, weight_rule, allow_duplicate)
        output_func(f"Prize '{name}' added.")
