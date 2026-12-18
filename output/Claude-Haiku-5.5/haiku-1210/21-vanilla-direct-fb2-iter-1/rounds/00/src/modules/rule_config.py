"""Lottery rule configuration: prizes, weight rules and repeat-win settings."""

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MAX_PRIZES = 5


class RuleConfig:
    """Holds the ordered list of prizes configured for a lottery."""

    def __init__(self):
        self._prizes = []

    def __len__(self) -> int:
        return len(self._prizes)

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize. Raises ValueError with a Chinese message on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("奖项名称必须唯一，该名称已存在。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置{MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def remove_prize(self, index: int) -> None:
        """Remove the prize at zero-based index."""
        if index < 0 or index >= len(self._prizes):
            raise ValueError("奖项序号无效。")
        del self._prizes[index]

    def reorder(self, order: list) -> None:
        """Reorder prizes. order is a list of zero-based indices that must be a permutation."""
        if sorted(order) != list(range(len(self._prizes))):
            raise ValueError("顺序无效，请包含每个奖项的序号且不重复。")
        self._prizes = [self._prizes[i] for i in order]

    def get_prizes(self) -> list:
        """Copy of prize configurations in draw order."""
        return [dict(p) for p in self._prizes]

    def has_repeat_risk(self) -> bool:
        """A repeat-winner risk exists if a prize allows repeats and another prize follows it."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def summary_text(self) -> str:
        """Human-readable rule summary."""
        lines = [f"奖项总数：{len(self._prizes)} / {MAX_PRIZES}"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"  {index}. {prize['name']} | 数量 {prize['quantity']} | "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | 重复中奖{repeat}"
            )
        if self.has_repeat_risk():
            lines.append("提示：存在重复中奖风险——允许重复中奖的奖项之后仍有其他奖项，同一人可能多次中奖。")
        return "\n".join(lines)
