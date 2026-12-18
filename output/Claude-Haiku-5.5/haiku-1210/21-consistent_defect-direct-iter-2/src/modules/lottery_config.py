"""Lottery prize rule configuration."""


MAX_PRIZES = 5

WEIGHT_RULE_NAMES = {
    "equal": "统一权重",
    "score": "积分权重(反比)",
    "tenure": "工龄权重(正比)",
}

WEIGHT_CHOICE_MAP = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryConfig:
    """Holds the ordered list of prizes configured for a draw."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self) -> list:
        """Return copies of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        """Add a prize after validating its settings. Returns the stored prize."""
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项")

        prize_name = str(name).strip()
        if not prize_name:
            raise ValueError("奖项名称不能为空")
        if any(prize["name"] == prize_name for prize in self._prizes):
            raise ValueError(f"奖项名称 '{prize_name}' 已存在")

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")

        if weight_rule not in WEIGHT_RULE_NAMES:
            raise ValueError("权重规则无效")

        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")

        prize = {
            "name": prize_name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        """Remove the prize at the given 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("奖项序号无效")
        del self._prizes[index]

    def reorder(self, order) -> None:
        """Reorder prizes using a permutation of 0-based indices."""
        order = list(order)
        if sorted(order) != list(range(len(self._prizes))):
            raise ValueError("顺序无效，必须包含每个奖项且不能重复")
        self._prizes = [self._prizes[i] for i in order]

    def get_prizes(self) -> list:
        return self.prizes

    def clear(self) -> None:
        self._prizes = []

    def has_duplicate_risk(self) -> bool:
        """True if some later prize allows previous winners to win again."""
        return any(prize["allow_duplicate"] for prize in self._prizes[1:])

    def summary_text(self) -> str:
        """Return the rule summary shown to the user."""
        lines = [
            "=== 奖项规则汇总 ===",
            f"{'序号':<6}{'奖项名称':<16}{'数量':<8}{'权重规则':<18}{'允许重复中奖'}",
        ]
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index:<6}{prize['name']:<16}{prize['quantity']:<8}"
                f"{WEIGHT_RULE_NAMES[prize['weight_rule']]:<18}"
                f"{'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)} / {MAX_PRIZES}")
        if self.has_duplicate_risk():
            lines.append("重复中奖风险: 存在 (部分员工可能获得多个奖项)")
        else:
            lines.append("重复中奖风险: 无")
        return "\n".join(lines)
