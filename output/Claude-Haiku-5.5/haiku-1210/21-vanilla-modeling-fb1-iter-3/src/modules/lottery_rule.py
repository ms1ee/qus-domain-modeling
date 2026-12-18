"""Lottery rule configuration: prizes, weight rules, and rule summary."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "均匀权重"),
    "2": ("score", "积分权重"),
    "3": ("tenure", "工龄权重"),
}

WEIGHT_RULE_LABELS = {rule: label for rule, label in WEIGHT_RULE_OPTIONS.values()}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "每位员工中奖概率相等。",
    "score": "中奖概率与参与积分成正比（个人权重 = 个人积分 / 总积分）。",
    "tenure": "中奖概率与工龄成正比（个人权重 = 个人工龄 / 总工龄）。",
}


class LotteryRuleError(ValueError):
    """Raised when a lottery rule configuration is invalid."""


class Prize:
    """A single prize configuration."""

    def __init__(self, name, quantity, weight_rule, allow_duplicate):
        self.name = name
        self.quantity = quantity
        self.weight_rule = weight_rule
        self.allow_duplicate = allow_duplicate

    def to_dict(self):
        return {
            "name": self.name,
            "quantity": self.quantity,
            "weight_rule": self.weight_rule,
            "allow_duplicate": self.allow_duplicate,
        }


class LotteryRule:
    """Collects and validates prize configuration for a draw."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        if len(self.prizes) >= MAX_PRIZES:
            raise LotteryRuleError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        name = str(name).strip()
        if not name:
            raise LotteryRuleError("奖项名称不能为空。")
        if any(prize.name == name for prize in self.prizes):
            raise LotteryRuleError("奖项名称已存在，名称必须唯一。")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise LotteryRuleError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise LotteryRuleError("权重规则无效。")
        prize = Prize(name, quantity, weight_rule, bool(allow_duplicate))
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise LotteryRuleError("奖项序号无效。")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def move_prize(self, from_index, to_index):
        """Move a prize to a new position in the draw order (0-based indexes)."""
        size = len(self.prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise LotteryRuleError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """A repeated-winner risk exists when any prize allows repeated wins."""
        return any(prize.allow_duplicate for prize in self.prizes)

    def to_prize_dicts(self):
        return [prize.to_dict() for prize in self.prizes]

    def confirm(self):
        if not self.prizes:
            raise LotteryRuleError("请至少添加一个奖项。")
        self.confirmed = True

    def summary_lines(self):
        """Rule summary (Chinese): prize list, total count, repeated-winner risk."""
        lines = ["—— 抽奖规则摘要 ——"]
        if not self.prizes:
            lines.append("  （尚未配置奖项）")
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {index}. {prize.name} | 名额：{prize.quantity} | "
                f"权重：{WEIGHT_RULE_LABELS[prize.weight_rule]} | "
                f"允许重复中奖：{'是' if prize.allow_duplicate else '否'}"
            )
        lines.append(f"奖项总数：{self.total_prizes} / {MAX_PRIZES}")
        lines.append("权重规则说明：")
        for rule, label in WEIGHT_RULE_LABELS.items():
            lines.append(f"  - {label}：{WEIGHT_RULE_DESCRIPTIONS[rule]}")
        lines.append(
            "重复中奖规则：允许重复的奖项，其中奖者仍可参与之后的抽奖；"
            "不允许重复的奖项，会排除此前所有中奖者，且其中奖者不再参与后续抽奖。"
        )
        if self.has_repeat_winner_risk():
            lines.append("提醒：存在重复中奖风险（部分奖项允许重复中奖）。")
        else:
            lines.append("重复中奖风险：无。")
        return lines
