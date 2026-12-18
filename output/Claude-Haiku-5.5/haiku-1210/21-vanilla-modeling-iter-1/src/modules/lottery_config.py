"""Lottery rule configuration: prizes, weight rules and risk checks."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class LotteryConfig:
    """Holds the configured prizes for one lottery.

    Each prize is a dict with keys:
        "name", "quantity", "weight_rule", "allow_duplicate"
    """

    def __init__(self):
        self.prizes = []
        self.user_confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a Chinese message on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise ValueError("奖项序号超出范围。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when repeats are allowed and several prizes exist."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def confirm(self):
        self.user_confirmed = True

    def as_engine_prizes(self):
        """Return copies of prize dicts in the format expected by LotteryEngine."""
        return [dict(p) for p in self.prizes]

    def summary_lines(self):
        """Return a printable rule summary."""
        lines = [f"奖项列表（共 {self.total_prizes} 个）："]
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "提醒：存在重复中奖风险——允许重复中奖的奖项中的获奖者可能在后续奖项中再次中奖。"
            )
        return lines
