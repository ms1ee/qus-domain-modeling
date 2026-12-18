"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_NAMES = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class LotteryRuleError(ValueError):
    """Raised when a prize configuration is invalid."""


class LotteryRuleConfigurator:
    """Holds the prize configuration and produces the rule summary."""

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def is_confirmed(self):
        return self._confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise LotteryRuleError("奖项名称不能为空")
        if any(p["name"] == name for p in self._prizes):
            raise LotteryRuleError(f"奖项名称已存在：{name}")
        if len(self._prizes) >= MAX_PRIZES:
            raise LotteryRuleError(f"最多只能配置 {MAX_PRIZES} 个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise LotteryRuleError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_NAMES:
            raise LotteryRuleError("权重规则必须为 equal、score 或 tenure")
        if not isinstance(allow_duplicate, bool):
            raise LotteryRuleError("是否允许重复中奖必须为布尔值")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "display_order": len(self._prizes) + 1,
        }
        self._prizes.append(prize)
        self._confirmed = False
        return dict(prize)

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another."""
        count = len(self._prizes)
        if not (1 <= from_position <= count and 1 <= to_position <= count):
            raise LotteryRuleError("奖项序号超出范围")
        item = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, item)
        self._renumber()
        self._confirmed = False

    def clear(self):
        self._prizes = []
        self._confirmed = False

    def confirm(self):
        if not self._prizes:
            raise LotteryRuleError("请至少配置一个奖项")
        self._confirmed = True

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible when several prizes exist and any allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary(self):
        lines = ["=== 抽奖规则摘要 ==="]
        lines.append(f"奖项总数: {len(self._prizes)} / {MAX_PRIZES}")
        lines.append(f"奖品总数: {self.total_quantity()}")
        for prize in self._prizes:
            repeat = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"  {prize['display_order']}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_NAMES[prize['weight_rule']]} | 重复中奖: {repeat}"
            )
        if self.has_repeat_risk():
            lines.append("重复中奖风险: 是（同一员工可能获得多个奖项，系统将按规则处理）")
        else:
            lines.append("重复中奖风险: 否")
        return "\n".join(lines)

    def _renumber(self):
        for index, prize in enumerate(self._prizes, start=1):
            prize["display_order"] = index
