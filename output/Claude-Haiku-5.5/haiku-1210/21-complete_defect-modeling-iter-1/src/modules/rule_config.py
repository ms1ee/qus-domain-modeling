"""Lottery rule configuration: prizes, weighting rules, summary and confirmation."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_OPTIONS = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfigurator:
    """Collects and validates the prize configuration for a lottery."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func
        self.prizes = []

    # ------------------------------------------------------------ data access
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating all of its fields. Returns the prize dict."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return prize

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self.prizes):
            raise ValueError("奖项序号无效。")
        return self.prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another (adjusts draw order)."""
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def has_repeat_winner_risk(self):
        """A repeat winner is possible when a prize allows repeats and a later prize exists."""
        return any(prize["allow_duplicate"] for prize in self.prizes[:-1])

    def summary_text(self):
        lines = ["=== Lottery Rule Summary ===", "Prize list (draw order):"]
        if not self.prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self.prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeat winners are possible. An employee who wins a prize that "
                "allows repeats may also be drawn in a later prize."
            )
        else:
            lines.append("No repeat-winner risk detected.")
        return "\n".join(lines)

    # ------------------------------------------------------- interactive flow
    def configure_interactively(self):
        """Run the interactive configuration. Returns the confirmed prize list or None."""
        self.prizes = []
        while True:
            self._output("")
            self._output("--- Lottery Configuration ---")
            self._output("1. Add prize")
            self._output("2. Remove prize")
            self._output("3. Change prize order")
            self._output("4. Finish configuration")
            self._output("0. Cancel")
            choice = self._ask("Select an option: ")

            if choice == "1":
                self._prompt_add_prize()
            elif choice == "2":
                self._prompt_remove_prize()
            elif choice == "3":
                self._prompt_reorder()
            elif choice == "4":
                if not self.prizes:
                    self._output("Please add at least one prize.")
                    continue
                self._output(self.summary_text())
                if self._ask("Confirm and start the draw? (y/n): ").lower() in ("y", "yes"):
                    return [dict(prize) for prize in self.prizes]
            elif choice == "0":
                return None
            else:
                self._output("Invalid option, please try again.")

    def _ask(self, prompt):
        return str(self._input(prompt)).strip()

    def _prompt_add_prize(self):
        if len(self.prizes) >= MAX_PRIZES:
            self._output(f"Maximum of {MAX_PRIZES} prizes reached.")
            return

        name = self._ask("Prize name: ")
        while True:
            text = self._ask("Number of items (positive integer): ")
            try:
                quantity = int(text)
                break
            except ValueError:
                self._output("Quantity must be a positive integer.")

        self._output("Weight rule:")
        self._output("  1. Uniform weighting (every employee has an equal chance)")
        self._output("  2. Points-based weighting (probability proportional to participation points)")
        self._output("  3. Tenure-based weighting (probability proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            option = self._ask("Select weight rule (1-3): ")
            weight_rule = WEIGHT_RULE_OPTIONS.get(option)
            if weight_rule is None:
                self._output("Invalid choice, please select 1, 2 or 3.")

        allow_text = self._ask("Allow repeated wins for this prize? (y/n): ").lower()
        allow_duplicate = allow_text in ("y", "yes")

        try:
            prize = self.add_prize(name, quantity, weight_rule, allow_duplicate)
            self._output(f"Prize '{prize['name']}' added.")
        except ValueError as exc:
            self._output(f"Error: {exc}")

    def _prompt_remove_prize(self):
        if not self.prizes:
            self._output("No prizes to remove.")
            return
        self._output(self.summary_text())
        text = self._ask("Enter prize number to remove: ")
        try:
            removed = self.remove_prize(int(text) - 1)
            self._output(f"Prize '{removed['name']}' removed.")
        except ValueError as exc:
            self._output(f"Error: {exc}")

    def _prompt_reorder(self):
        if len(self.prizes) < 2:
            self._output("At least two prizes are needed to change the order.")
            return
        self._output(self.summary_text())
        try:
            source = int(self._ask("Enter prize number to move: ")) - 1
            target = int(self._ask("Enter new position: ")) - 1
            self.move_prize(source, target)
            self._output("Prize order updated.")
        except ValueError as exc:
            self._output(f"Error: {exc}")
