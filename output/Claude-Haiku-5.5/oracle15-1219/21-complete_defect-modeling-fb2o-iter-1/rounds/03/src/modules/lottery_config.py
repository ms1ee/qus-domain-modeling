"""Lottery rule configuration: prizes, weighting rules and repeat-win settings."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class ConfigError(Exception):
    """Raised when a lottery configuration operation is invalid."""


class LotteryConfiguration:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self):
        self.max_prizes = MAX_PRIZES
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self):
        """Ordered copies of the prize definitions."""
        return [dict(prize, order=index) for index, prize in enumerate(self._prizes, start=1)]

    def add_prize(self, name, quantity, weight_rule, allow_repeat):
        name = (name or "").strip()
        if not name:
            raise ConfigError("奖项名称不能为空")
        if len(self._prizes) >= self.max_prizes:
            raise ConfigError(f"最多只能设置 {self.max_prizes} 个奖项")
        if any(prize["name"] == name for prize in self._prizes):
            raise ConfigError(f"奖项名称已存在：{name}")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ConfigError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ConfigError("权重规则无效")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_repeat),
        })
        self.confirmed = False

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise ConfigError("奖项编号无效")
        del self._prizes[index]
        self.confirmed = False

    def move_prize(self, from_index, to_index):
        count = len(self._prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ConfigError("奖项编号无效")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """A repeat-winner risk exists when a later prize allows previous winners to win again."""
        return any(prize["allow_duplicate"] for prize in self._prizes[1:])

    def summary_text(self):
        lines = [
            "=== Lottery Rule Summary ===",
            f"Total prizes: {len(self._prizes)} (maximum {self.max_prizes})",
        ]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append(f"{'No.':<5}{'Prize':<20}{'Quantity':>9}  {'Weighting':<26}{'Repeat wins'}")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index:<5}{prize['name']:<20}{prize['quantity']:>9}  "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]:<26}"
                f"{'Allowed' if prize['allow_duplicate'] else 'Not allowed'}"
            )
        return "\n".join(lines)

    def confirm(self):
        if not self._prizes:
            raise ConfigError("请至少添加一个奖项")
        self.confirmed = True
