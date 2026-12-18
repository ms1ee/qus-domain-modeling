"""Lottery rule configuration: prizes, weighting rules and confirmation."""

from dataclasses import dataclass

MAX_PRIZES = 5
WEIGHT_RULE_NAMES = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}
WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "均匀加权：每位员工中奖概率相同。",
    "score": "积分加权：中奖概率与参与积分成反比（权重 = (1/积分+1) / 总和）。",
    "tenure": "工龄加权：中奖概率与工龄（月）成正比（权重 = 个人工龄 / 总工龄）。",
}


@dataclass
class Prize:
    """A configured prize."""

    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool
    order: int = 0

    def to_engine_dict(self):
        """Convert to the dict format expected by LotteryEngine."""
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }


class LotteryRule:
    """Holds the prize configuration and its confirmation state."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a Chinese message on invalid input."""
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize.name == name for prize in self.prizes):
            raise ValueError(f"奖项名称「{name}」已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_NAMES:
            raise ValueError("权重规则无效，请从 equal / score / tenure 中选择。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = Prize(name, quantity, weight_rule, allow_duplicate)
        self.prizes.append(prize)
        self._refresh_orders()
        self.confirmed = False
        return prize

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        removed = self.prizes.pop(index)
        self._refresh_orders()
        self.confirmed = False
        return removed

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another (adjusts draw order)."""
        size = len(self.prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self._refresh_orders()
        self.confirmed = False

    def _refresh_orders(self):
        for position, prize in enumerate(self.prizes, start=1):
            prize.order = position

    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when repeats are allowed and multiple prizes exist."""
        return self.total_prizes > 1 and any(prize.allow_duplicate for prize in self.prizes)

    def confirm(self):
        """Confirm the configured rules so the draw may start."""
        if not self.prizes:
            raise ValueError("请至少配置一个奖项后再确认。")
        self.confirmed = True

    def to_engine_dicts(self):
        return [prize.to_engine_dict() for prize in self.prizes]

    def summary_text(self):
        """Return a Chinese rule summary block."""
        lines = ["========== 抽奖规则摘要 =========="]
        if not self.prizes:
            lines.append("尚未配置奖项。")
        for prize in self.prizes:
            lines.append(
                f"  {prize.order}. {prize.name} | 数量：{prize.quantity} | "
                f"权重：{WEIGHT_RULE_NAMES[prize.weight_rule]} | "
                f"允许重复中奖：{'是' if prize.allow_duplicate else '否'}"
            )
        lines.append(f"奖项总数：{self.total_prizes}")
        if self.has_repeat_winner_risk():
            lines.append("警告：存在重复中奖风险，同一员工可能在多个奖项中中奖。")
        lines.append("=" * 34)
        return "\n".join(lines)

    @staticmethod
    def describe_weight_rules():
        return "\n".join(WEIGHT_RULE_DESCRIPTIONS.values())
