"""Lottery rule configuration: prizes, weight rules, repeat-win policy."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "统一权重 (Uniform)",
    "score": "积分权重 (Points-based)",
    "tenure": "工龄权重 (Tenure-based)",
}


class RuleConfigError(ValueError):
    """Raised when a prize or rule configuration is invalid."""


class LotteryRuleConfigurator:
    """Holds and validates prize configuration."""

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    @property
    def total_prizes(self):
        return len(self._prizes)

    @property
    def confirmed(self):
        return self._confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能配置 {MAX_PRIZES} 个奖项")
        if any(p["name"] == name for p in self._prizes):
            raise RuleConfigError(f"奖项名称已存在: {name}")
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise RuleConfigError("奖项数量必须为正整数")
        if quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("权重规则无效，请选择 equal / score / tenure")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "order": len(self._prizes) + 1,
        })
        self._confirmed = False

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("奖项序号无效")
        self._prizes.pop(index)
        self._reassign_orders()
        self._confirmed = False

    def move_prize(self, from_index, to_index):
        """Move a prize (0-based indexes) to a new position in the draw order."""
        if not (0 <= from_index < len(self._prizes) and 0 <= to_index < len(self._prizes)):
            raise RuleConfigError("奖项序号无效")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._reassign_orders()
        self._confirmed = False

    def _reassign_orders(self):
        for position, prize in enumerate(self._prizes, start=1):
            prize["order"] = position

    def has_repeat_winner_risk(self):
        """Risk exists when a prize allows repeat wins and later prizes follow it."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def build_summary(self):
        lines = ["奖项列表 (Prize List):"]
        for prize in self._prizes:
            lines.append(
                f"  {prize['order']}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数 (Total prizes): {self.total_prizes}")
        lines.append(f"中奖总名额 (Total slots): {self.total_quantity()}")
        if self.has_repeat_winner_risk():
            lines.append("警告: 存在重复中奖风险，允许重复中奖的奖项之后的奖项可能出现同一中奖者。")
        return "\n".join(lines)

    def confirm(self):
        if not self._prizes:
            raise RuleConfigError("请至少配置一个奖项")
        self._confirmed = True

    def to_engine_prizes(self):
        """Prize dictionaries in draw order, as expected by LotteryEngine."""
        return [dict(p) for p in self._prizes]
