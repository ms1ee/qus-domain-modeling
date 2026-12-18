"""Lottery rule configuration: prizes, weighting rules and repeat-winner risk."""

from datetime import datetime


MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "统一权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "每位员工中奖概率相等。",
    "score": "中奖概率与参与积分成反比（个人权重 = (1/(积分+1)) / 候选人权重总和）。",
    "tenure": "中奖概率与在职月数成正比（个人权重 = 个人工龄 / 候选人工龄总和）。",
}


class LotteryRuleError(Exception):
    """Raised when a lottery rule configuration is invalid. Message is in Chinese."""


class LotteryRule:
    """Holds the configured prizes and the confirmation state of the rule."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False
        self.configured_at = None

    @property
    def total_prizes(self) -> int:
        return len(self._prizes)

    @property
    def prizes(self) -> list:
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        """Add a prize after validating every configuration item."""
        name = str(name).strip()
        if not name:
            raise LotteryRuleError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise LotteryRuleError(f"奖项数量最多为 {MAX_PRIZES} 个。")
        if any(prize["name"].lower() == name.lower() for prize in self._prizes):
            raise LotteryRuleError(f"奖项名称已存在：{name}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise LotteryRuleError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise LotteryRuleError(f"无效的权重规则：{weight_rule}")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "draw_order": len(self._prizes) + 1,
        }
        self._prizes.append(prize)
        self.confirmed = False
        self._renumber()
        return dict(prize)

    def remove_prize(self, index: int) -> None:
        """Remove a prize by 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise LotteryRuleError("奖项序号无效。")
        del self._prizes[index]
        self.confirmed = False
        self._renumber()

    def move_prize(self, source_index: int, target_index: int) -> None:
        """Move a prize to a new position in the draw order (0-based indices)."""
        count = len(self._prizes)
        if not (0 <= source_index < count and 0 <= target_index < count):
            raise LotteryRuleError("奖项序号无效。")
        prize = self._prizes.pop(source_index)
        self._prizes.insert(target_index, prize)
        self.confirmed = False
        self._renumber()

    def _renumber(self) -> None:
        for position, prize in enumerate(self._prizes, start=1):
            prize["draw_order"] = position

    def has_repeat_winner_risk(self) -> bool:
        """True if any prize allows repeated winners, meaning someone may win more than once."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def get_engine_prizes(self) -> list:
        """Prizes in draw order, in the format expected by LotteryEngine.execute_lottery."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self._prizes
        ]

    def summary_lines(self) -> list:
        """Human readable rule summary (Chinese)."""
        lines = [f"奖项总数：{self.total_prizes}", "抽取顺序及配置："]
        for prize in self._prizes:
            lines.append(
                f"  {prize['draw_order']}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        if self.has_repeat_winner_risk():
            lines.append("风险提示：存在允许重复中奖的奖项，同一员工可能多次中奖。")
        else:
            lines.append("风险提示：未配置重复中奖，同一员工不会在不同奖项中重复中奖。")
        return lines

    def confirm(self) -> None:
        """Mark the rule as confirmed by the user."""
        if not self._prizes:
            raise LotteryRuleError("尚未配置任何奖项，无法确认。")
        self.confirmed = True
        self.configured_at = datetime.now()
