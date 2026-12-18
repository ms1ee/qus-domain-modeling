"""Lottery rule configuration: prizes, weighting rules and confirmation."""

MAX_PRIZES = 5

WEIGHT_LABELS = {
    "equal": "均等权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class LotteryRuleConfig:
    """Holds the configured prize list and the user's confirmation state."""

    def __init__(self):
        self.prizes: list[dict] = []
        self.user_confirmed: bool = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("重复中奖设置必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.user_confirmed = False
        return prize

    def remove_prize(self, index: int) -> dict:
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self.prizes):
            raise ValueError("奖项序号无效。")
        self.user_confirmed = False
        return self.prizes.pop(index)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one zero-based position to another (adjusts draw order)."""
        size = len(self.prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self.user_confirmed = False

    def has_repeat_risk(self) -> bool:
        """A winner of a prize allowing repeats stays in the pool for later prizes."""
        last = len(self.prizes) - 1
        return any(prize["allow_duplicate"] for index, prize in enumerate(self.prizes) if index < last)

    def to_engine_prizes(self) -> list[dict]:
        """Return prize dicts in draw order, as expected by LotteryEngine."""
        return [dict(prize) for prize in self.prizes]

    def confirm(self) -> None:
        if not self.prizes:
            raise ValueError("请先配置至少一个奖项。")
        self.user_confirmed = True

    def summary_text(self) -> str:
        lines = ["===== 抽奖规则概要 ====="]
        if not self.prizes:
            lines.append("  (未配置奖项)")
        for index, prize in enumerate(self.prizes, start=1):
            repeat = "是" if prize["allow_duplicate"] else "否"
            lines.append(
                f"  {index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_LABELS[prize['weight_rule']]} | 允许重复中奖: {repeat}"
            )
        lines.append(f"奖项总数: {len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "风险提示: 存在重复中奖风险，允许重复中奖的奖项中的获奖者可能在后续奖项中再次中奖。"
            )
        return "\n".join(lines)
