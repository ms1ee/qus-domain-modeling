"""Lottery prize rule configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (统一权重)",
    "score": "Points-based weighting (积分权重)",
    "tenure": "Tenure-based weighting (工龄权重)",
}


class PrizeRuleManager:
    """Stores and validates the prize configuration."""

    def __init__(self):
        self._prizes = []

    def get_prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(p) for p in self._prizes]

    def count(self):
        return len(self._prizes)

    def clear(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field. Returns the stored prize."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称“{name}”已存在，奖项名称必须唯一。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加{MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure 之一。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("奖项序号无效。")
        return self._prizes.pop(index)

    def reorder(self, new_order):
        """Reorder prizes using a permutation of 0-based indices."""
        if sorted(new_order) != list(range(len(self._prizes))):
            raise ValueError("排序无效：必须包含每个奖项序号且只出现一次。")
        self._prizes = [self._prizes[i] for i in new_order]

    def has_repeat_risk(self):
        """A repeat-winner risk exists when a prize allows repeat winners
        and there is more than one prize to draw."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self):
        """Return a human-readable rule summary (Chinese)."""
        lines = ["========== 抽奖规则汇总 =========="]
        if not self._prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)
        total_items = 0
        for idx, prize in enumerate(self._prizes, start=1):
            total_items += prize["quantity"]
            lines.append(
                f"{idx}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数：{len(self._prizes)}")
        lines.append(f"中奖名额总数：{total_items}")
        if self.has_repeat_risk():
            lines.append("提醒：存在重复中奖风险——部分奖项允许中奖者参与后续奖项抽取。")
        else:
            lines.append("重复中奖风险：无。")
        return "\n".join(lines)
