"""Lottery rule configuration: prizes, weighting rules and summary."""

from datetime import datetime

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

WEIGHT_RULE_EXPLANATIONS = {
    "equal": "均匀加权：每位员工中奖概率相等。",
    "score": "积分加权：中奖概率与参与积分成正比，个人权重 = 个人积分 / 总积分。",
    "tenure": "工龄加权：中奖概率与工龄成正比，个人权重 = 个人工龄 / 总工龄。",
}


class ConfigurationError(Exception):
    """Raised when a lottery rule configuration is invalid."""


class LotteryConfiguration:
    """Holds the prize list and rules for one lottery."""

    def __init__(self):
        self.created_at = datetime.now()
        self.prizes = []
        self.confirmed = False

    @property
    def prize_count(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every attribute."""
        name = (name or "").strip()
        if not name:
            raise ConfigurationError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ConfigurationError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ConfigurationError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ConfigurationError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ConfigurationError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ConfigurationError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "order": len(self.prizes) + 1,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def set_order(self, new_order):
        """Reorder prizes. `new_order` is a list of 1-based indexes of current prizes."""
        count = len(self.prizes)
        if sorted(new_order) != list(range(1, count + 1)):
            raise ConfigurationError("顺序无效，请输入全部奖项的序号，每个序号只出现一次。")
        self.prizes = [self.prizes[index - 1] for index in new_order]
        for position, prize in enumerate(self.prizes, start=1):
            prize["order"] = position
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """A repeated-winner risk exists when there are several prizes and repeats are allowed."""
        return len(self.prizes) >= 2 and any(p["allow_duplicate"] for p in self.prizes)

    def to_engine_prizes(self):
        """Prize dictionaries in draw order, as expected by LotteryEngine."""
        return [dict(prize) for prize in self.prizes]

    def summary_text(self):
        """Rule summary shown to the user before the draw."""
        lines = ["=== 抽奖规则摘要 ===", f"奖项总数：{self.prize_count}"]
        for prize in self.prizes:
            lines.append(
                f"  {prize['order']}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        used_rules = []
        for prize in self.prizes:
            if prize["weight_rule"] not in used_rules:
                used_rules.append(prize["weight_rule"])
        lines.append("权重说明：")
        for rule in used_rules:
            lines.append(f"  - {WEIGHT_RULE_EXPLANATIONS[rule]}")
        if self.has_repeat_winner_risk():
            lines.append(
                "警告：存在重复中奖风险——允许重复中奖的奖项中的员工可能在其他奖项中再次中奖。"
            )
        return "\n".join(lines)
