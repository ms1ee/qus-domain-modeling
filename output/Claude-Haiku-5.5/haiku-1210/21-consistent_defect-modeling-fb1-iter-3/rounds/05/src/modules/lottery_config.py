"""Lottery rule configuration: prizes, weighting rules and summary."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权（与积分成反比）",
    "tenure": "工龄加权（与工龄成正比）",
}


class ConfigError(Exception):
    """Raised when a lottery rule configuration is invalid."""


class LotteryConfiguration:
    """Holds the ordered list of prizes for one lottery."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize to the configuration after validating its fields."""
        name = (name or "").strip()
        if not name:
            raise ConfigError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self._prizes):
            raise ConfigError(f"奖项名称“{name}”已存在")
        if len(self._prizes) >= MAX_PRIZES:
            raise ConfigError(f"最多只能添加 {MAX_PRIZES} 个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ConfigError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ConfigError("加权规则无效")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "draw_order": len(self._prizes) + 1,
        })

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based positions, e.g. [2, 1, 3]."""
        count = len(self._prizes)
        try:
            order = [int(item) for item in new_order]
        except (TypeError, ValueError):
            raise ConfigError("顺序必须为序号整数")
        if sorted(order) != list(range(1, count + 1)):
            raise ConfigError(f"顺序无效，请输入 1 到 {count} 的每个序号各一次")
        reordered = [self._prizes[i - 1] for i in order]
        for position, prize in enumerate(reordered, 1):
            prize["draw_order"] = position
        self._prizes = reordered

    @property
    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when several prizes exist and any prize allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def to_engine_prizes(self):
        """Return prize dicts in the format expected by LotteryEngine.execute_lottery."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self._prizes
        ]

    def summary_text(self):
        """Return the rule summary shown before the draw starts."""
        lines = ["---- 抽奖规则摘要 ----", f"奖项总数: {self.total_prizes}"]
        for prize in self._prizes:
            lines.append(
                f"{prize['draw_order']}. {prize['name']} | 数量: {prize['quantity']} | "
                f"加权规则: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"重复中奖风险: {'存在' if self.has_repeat_winner_risk else '不存在'}")
        return "\n".join(lines)
