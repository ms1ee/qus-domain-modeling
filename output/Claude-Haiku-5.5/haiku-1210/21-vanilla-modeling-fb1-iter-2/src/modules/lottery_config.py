"""Lottery rule configuration: prizes, weighting rules and repeat-win settings."""

MAX_PRIZES = 5
WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryConfiguration:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self, max_prizes=MAX_PRIZES):
        self.max_prizes = max_prizes
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError if any setting is invalid."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self.prizes) >= self.max_prizes:
            raise ValueError(f"最多只能配置 {self.max_prizes} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("重复中奖设置必须为布尔值。")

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

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based current positions, e.g. [2, 1, 3]."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("排序无效：必须包含每个奖项的编号且不重复。")
        self.prizes = [self.prizes[position - 1] for position in new_order]
        self._renumber()
        self.confirmed = False

    def _renumber(self):
        for index, prize in enumerate(self.prizes, start=1):
            prize["order"] = index

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self.prizes)

    def has_repeat_risk(self):
        """A repeat-winner risk exists if a prize allowing repeats is followed by another prize."""
        return any(prize["allow_duplicate"] for prize in self.prizes[:-1])

    def confirm(self):
        if not self.prizes:
            raise ValueError("请至少配置一个奖项。")
        self.confirmed = True

    def to_engine_prizes(self):
        """Return prizes in the format expected by LotteryEngine.execute_lottery."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self.prizes
        ]

    def format_summary(self):
        """Return the rule summary shown before the draw starts."""
        lines = [
            "----- Lottery Rule Summary -----",
            f"Total prizes: {len(self.prizes)} (maximum {self.max_prizes})",
            f"Total winners: {self.total_quantity()}",
        ]
        for prize in self.prizes:
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['order']}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat_text}"
            )
        if self.has_repeat_risk():
            lines.append("WARNING: There is a risk of repeated winners. A prize that allows "
                         "repeats keeps its winners eligible for later prizes.")
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)
