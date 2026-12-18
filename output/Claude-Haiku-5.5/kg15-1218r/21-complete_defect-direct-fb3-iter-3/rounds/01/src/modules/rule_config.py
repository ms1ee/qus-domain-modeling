"""Lottery rule configuration: prizes, weight rules and repeat-winner risk."""


MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validation."""
        name = str(name).strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("权重规则无效，必须为 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at the 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("无效的奖项序号。")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another (changes draw order)."""
        if not 0 <= from_index < len(self._prizes) or not 0 <= to_index < len(self._prizes):
            raise RuleConfigError("无效的奖项序号。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def clear(self):
        self._prizes = []

    def total_prizes(self):
        return len(self._prizes)

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self):
        """A repeated-winner risk exists when any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def summary_text(self):
        """Return a human-readable rule summary."""
        lines = ["Prize rule summary:"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
            return "\n".join(lines)
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"  {index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat winners: {repeat}"
            )
        lines.append(f"Total prizes: {self.total_prizes()}")
        lines.append(f"Total winners: {self.total_quantity()}")
        return "\n".join(lines)
