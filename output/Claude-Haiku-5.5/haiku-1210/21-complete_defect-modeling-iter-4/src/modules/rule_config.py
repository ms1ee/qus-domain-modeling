"""Lottery rule configuration: prizes, weighting rules and confirmation."""


WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_DESCRIPTIONS = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

POSITION_COLORS = ("red", "blue", "green")


class RuleConfiguration:
    """Holds the prize configuration for a lottery."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def reset(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Returns a copy of the stored prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError("奖项名称已存在，必须唯一")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError("最多只能设置 5 个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_DESCRIPTIONS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")

        position = len(self.prizes)
        color = POSITION_COLORS[position] if position < len(POSITION_COLORS) else "default"
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "order": position + 1,
            "display_color": color,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another."""
        total = len(self.prizes)
        if not (1 <= from_position <= total and 1 <= to_position <= total):
            raise ValueError("奖项序号超出范围")
        prize = self.prizes.pop(from_position - 1)
        self.prizes.insert(to_position - 1, prize)
        self._reindex()
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """Repeated winners are possible when some prize allows repeats and there are several prizes."""
        return len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes)

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self.prizes)

    def summary_text(self):
        lines = ["=== Rule Summary ===", f"Total prizes: {len(self.prizes)}"]
        for prize in self.prizes:
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['order']}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {WEIGHT_DESCRIPTIONS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        return "\n".join(lines)

    def engine_prizes(self):
        """Return prize dicts in the format expected by LotteryEngine."""
        return [dict(prize) for prize in self.prizes]

    def confirm(self):
        if not self.prizes:
            raise ValueError("尚未配置任何奖项")
        self.confirmed = True

    def _reindex(self):
        for position, prize in enumerate(self.prizes):
            prize["order"] = position + 1
            prize["display_color"] = (
                POSITION_COLORS[position] if position < len(POSITION_COLORS) else "default"
            )
