"""Lottery rule configuration: prizes, weighting rules and confirmation."""

MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}


class RuleConfigurator:
    """Collects prize definitions and confirms them with the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes: list[dict] = []

    # -------------------------------------------------------- programmatic API
    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize. Raises ValueError on invalid configuration."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖品数量必须为正整数")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError("权重规则无效")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize to a new position (0-based indices)."""
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise ValueError("序号超出范围")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible if a later prize allows duplicates."""
        return any(prize["allow_duplicate"] for index, prize in enumerate(self.prizes) if index > 0)

    def summary_lines(self) -> list[str]:
        lines = ["==== Lottery Rule Summary ===="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return lines
        lines.append("Prize list (draw order):")
        for index, prize in enumerate(self.prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        return lines

    # ------------------------------------------------------------ interactive
    def configure_interactive(self) -> list[dict] | None:
        """Interactive configuration. Returns confirmed prizes, or None if cancelled."""
        self.prizes = []
        while True:
            self._print("")
            self._print("1. Add prize")
            self._print("2. Adjust prize order")
            self._print("3. Finish configuration")
            self._print("4. Cancel")
            choice = self._ask("Select an option: ")

            if choice == "1":
                if len(self.prizes) >= MAX_PRIZES:
                    self._print(f"Maximum of {MAX_PRIZES} prizes reached.")
                else:
                    self._add_prize_interactive()
            elif choice == "2":
                if not self.prizes:
                    self._print("No prizes to reorder.")
                else:
                    self._reorder_interactive()
            elif choice == "3":
                if not self.prizes:
                    self._print("Please add at least one prize.")
                    continue
                self._print("")
                for line in self.summary_lines():
                    self._print(line)
                if self.has_repeat_risk():
                    self._print("WARNING: Repeated winners are possible under the current rules.")
                if self._ask_yes_no("Confirm rules and start the draw? (y/n): "):
                    return [dict(prize) for prize in self.prizes]
            elif choice == "4":
                return None
            else:
                self._print("Invalid option, please try again.")

    def _add_prize_interactive(self) -> None:
        name = self._ask("Prize name: ")
        try:
            quantity = int(self._ask("Number of items (positive integer): "))
        except ValueError:
            self._print("Quantity must be a positive integer.")
            return
        self._print("Weight rule:")
        for key, (_, label) in WEIGHT_OPTIONS.items():
            self._print(f"  {key}. {label}")
        option = self._ask("Select weight rule (1-3): ")
        if option not in WEIGHT_OPTIONS:
            self._print("Invalid weight rule.")
            return
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        try:
            self.add_prize(name, quantity, WEIGHT_OPTIONS[option][0], allow_duplicate)
            self._print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            self._print(f"Error: {exc}")

    def _reorder_interactive(self) -> None:
        for line in self.summary_lines():
            self._print(line)
        try:
            source = int(self._ask("Prize number to move: ")) - 1
            target = int(self._ask("New position: ")) - 1
            self.move_prize(source, target)
            self._print("Prize order updated.")
        except ValueError as exc:
            self._print(f"Error: {exc}")

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please enter y or n.")
