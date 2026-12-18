"""Lottery rule configuration: prizes, ordering, risk check and confirmation."""

from modules.models import WEIGHT_RULES, Prize

MAX_PRIZES = 5
WEIGHT_MENU = {"1": "equal", "2": "score", "3": "tenure"}


class RuleConfigurator:
    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []
        self.user_confirmed = False

    # ----- prize management ---------------------------------------------

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> Prize:
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(p.name == name for p in self.prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置{MAX_PRIZES}个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("权重规则无效，必须为 equal、score 或 tenure")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")
        prize = Prize(name, quantity, weight_rule, allow_duplicate)
        self.prizes.append(prize)
        return prize

    def move_prize(self, from_index, to_index):
        """Move a prize; indices are 0-based."""
        count = len(self.prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("奖项序号超出范围")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def total_prizes(self) -> int:
        return len(self.prizes)

    def has_repeated_winner_risk(self) -> bool:
        return len(self.prizes) > 1 and any(p.allow_duplicate for p in self.prizes)

    def to_engine_prizes(self):
        return [p.to_dict() for p in self.prizes]

    # ----- summary -------------------------------------------------------

    def summary_text(self) -> str:
        lines = ["---- Rule Summary ----"]
        for i, p in enumerate(self.prizes, start=1):
            repeat = "allowed" if p.allow_duplicate else "not allowed"
            lines.append(
                f"{i}. {p.name} | quantity: {p.quantity} | "
                f"weighting: {WEIGHT_RULES[p.weight_rule]} | repeated wins: {repeat}"
            )
        lines.append(f"Total prizes: {self.total_prizes()}")
        if self.has_repeated_winner_risk():
            lines.append(
                "WARNING: Risk of repeated winners - some employees may win more than one prize."
            )
        return "\n".join(lines)

    # ----- interactive configuration ------------------------------------

    def configure_interactively(self) -> bool:
        """Runs the configuration dialog. Returns True if the user confirmed the draw."""
        self.prizes = []
        self.user_confirmed = False
        self._print("\n=== Lottery Rule Configuration ===")
        while len(self.prizes) < MAX_PRIZES:
            self._print(f"\n-- Prize {len(self.prizes) + 1} (max {MAX_PRIZES}) --")
            name = self._input("Prize name (leave empty to finish): ").strip()
            if not name:
                if self.prizes:
                    break
                self._print("At least one prize is required.")
                continue
            if any(p.name == name for p in self.prizes):
                self._print("Prize name must be unique. Please enter another name.")
                continue
            quantity = self._ask_positive_int("Number of items: ")
            weight_rule = self._ask_weight_rule()
            allow_dup = self._ask_yes_no("Allow repeated wins for this prize? (y/N): ")
            try:
                self.add_prize(name, quantity, weight_rule, allow_dup)
                self._print(f"Prize '{name}' added.")
            except ValueError as exc:
                self._print(f"Error: {exc}")

        if self.total_prizes() >= MAX_PRIZES:
            self._print("Maximum number of prizes reached.")

        if self.total_prizes() > 1 and self._ask_yes_no("Adjust prize draw order? (y/N): "):
            self._reorder()

        self._print("")
        self._print(self.summary_text())
        if not self._ask_yes_no("Confirm rules and start the draw? (y/N): "):
            self._print("Draw cancelled.")
            return False
        self.user_confirmed = True
        return True

    def _reorder(self):
        self._print("Current order:")
        for i, p in enumerate(self.prizes, start=1):
            self._print(f"  {i}. {p.name}")
        while True:
            text = self._input("Move prize (format: FROM TO, e.g. 2 1; empty to finish): ").strip()
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                self._print("Invalid format. Example: 2 1")
                continue
            try:
                self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                self._print(f"Error: {exc}")
                continue
            self._print("New order:")
            for i, p in enumerate(self.prizes, start=1):
                self._print(f"  {i}. {p.name}")

    def _ask_positive_int(self, prompt) -> int:
        while True:
            text = self._input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._print("Please enter a positive integer.")

    def _ask_weight_rule(self) -> str:
        self._print("Weighting rule: 1) uniform  2) points-based  3) tenure-based")
        while True:
            choice = self._input("Select weighting rule (1/2/3): ").strip()
            if choice in WEIGHT_MENU:
                return WEIGHT_MENU[choice]
            self._print("Please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt) -> bool:
        return self._input(prompt).strip().lower() in ("y", "yes")
