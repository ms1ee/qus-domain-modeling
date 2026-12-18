"""Lottery rule (prize) configuration."""


VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}
MAX_PRIZES = 5


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Stores and validates the list of prizes."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    def is_empty(self):
        return not self._prizes

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating its configuration."""
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"奖项数量最多为 {MAX_PRIZES} 个")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"奖项名称已存在：{name}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise RuleConfigError("权重规则无效，请选择 equal / score / tenure")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def remove_prize(self, index):
        """Remove the prize at the given zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("奖项序号无效")
        return self._prizes.pop(index)

    def move_prize(self, index, step):
        """Move a prize up (step=-1) or down (step=1) in the draw order."""
        target = index + step
        if not 0 <= index < len(self._prizes) or not 0 <= target < len(self._prizes):
            raise RuleConfigError("无法移动该奖项")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]

    def has_repeat_risk(self):
        """A repeat-winner risk exists if a prize that allows repeats is followed by other prizes."""
        return any(prize["allow_duplicate"] for prize in self._prizes[:-1])

    def summary_text(self):
        """Return a human-readable rule summary."""
        lines = ["========== 抽奖规则摘要 =========="]
        if not self._prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append("警告：存在重复中奖风险，已允许重复中奖的奖项中奖者可能在后续奖项中再次中奖。")
        else:
            lines.append("未发现重复中奖风险。")
        return "\n".join(lines)
