"""Lottery rule configuration: prizes, ordering, validation and summary."""

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}
MAX_PRIZES = 5


class RuleConfig:
    """Holds the ordered list of prizes for a draw."""

    def __init__(self):
        self._prizes = []

    def __len__(self):
        return len(self._prizes)

    def is_empty(self):
        return not self._prizes

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating all fields. Raises ValueError on error."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("加权方式无效，应为 equal / score / tenure。")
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

    def remove_prize(self, index):
        """Remove the prize at a zero-based index."""
        self._check_index(index)
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based index to another."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self):
        """Return prizes in draw order as independent copies."""
        return [dict(p) for p in self._prizes]

    def has_repeat_risk(self):
        """True if a prize allowing repeats is followed by another prize.

        Winners of such a prize may be drawn again later, so repeated winners
        are possible.
        """
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def summary_lines(self):
        """Return the human-readable rule summary as a list of lines."""
        lines = [
            "========== 抽奖规则摘要 ==========",
            f"奖项总数: {len(self._prizes)} / {MAX_PRIZES}",
        ]
        for index, prize in enumerate(self._prizes, start=1):
            label = WEIGHT_RULE_LABELS[prize["weight_rule"]]
            repeat = "是" if prize["allow_duplicate"] else "否"
            lines.append(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"加权方式: {label} | 允许重复中奖: {repeat}"
            )
        if self.has_repeat_risk():
            lines.append(
                "[警告] 存在重复中奖风险：允许重复中奖的奖项之后仍有其他奖项，"
                "其中奖者可能再次中奖。"
            )
        else:
            lines.append("未检测到重复中奖风险。")
        lines.append("=" * 34)
        return lines

    def _check_index(self, index):
        if not isinstance(index, int) or index < 0 or index >= len(self._prizes):
            raise ValueError("奖项序号无效。")
