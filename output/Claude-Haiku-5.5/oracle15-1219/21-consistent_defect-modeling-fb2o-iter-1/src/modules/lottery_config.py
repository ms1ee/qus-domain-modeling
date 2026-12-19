"""Lottery rule configuration: prizes, weighting rules and confirmation."""

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "均匀权重（每人概率相等）",
    "score": "积分权重（概率与参与积分成反比）",
    "tenure": "工龄权重（概率与工龄成正比）",
}


class ConfigurationError(Exception):
    """Raised when a lottery rule configuration step is invalid."""


class LotteryConfiguration:
    """Holds the ordered list of prizes and the confirmation state."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []
        self._confirmed = False

    @property
    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self):
        """Number of configured prizes."""
        return len(self._prizes)

    @property
    def confirmed(self):
        """Whether the configuration has been confirmed by the user."""
        return self._confirmed

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize to the end of the order."""
        name = (name or "").strip()
        if not name:
            raise ConfigurationError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self._prizes):
            raise ConfigurationError(f"奖项名称「{name}」已存在，名称必须唯一")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ConfigurationError(f"最多只能配置 {self.MAX_PRIZES} 个奖项")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ConfigurationError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ConfigurationError("权重规则无效，请从 equal / score / tenure 中选择")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )
        self._confirmed = False

    def remove_prize(self, index):
        """Remove a prize by 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ConfigurationError("奖项序号无效")
        del self._prizes[index]
        self._confirmed = False

    def move_prize(self, index, step):
        """Move a prize up (step=-1) or down (step=+1) in draw order."""
        target = index + step
        if not 0 <= index < len(self._prizes):
            raise ConfigurationError("奖项序号无效")
        if not 0 <= target < len(self._prizes):
            raise ConfigurationError("无法继续移动该奖项")
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        self._confirmed = False

    def has_repeat_winner_risk(self):
        """Repeat winners are possible when there are several prizes and any prize allows repeats."""
        return len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes)

    def to_engine_prizes(self):
        """Return prizes in the format expected by LotteryEngine."""
        return self.prizes

    def summary_lines(self):
        """Build the rule summary as a list of text lines."""
        lines = ["===== 抽奖规则摘要 ====="]
        if not self._prizes:
            lines.append("尚未配置任何奖项")
            return lines
        for order, prize in enumerate(self._prizes, start=1):
            repeat_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"{order}. {prize['name']} | 数量 {prize['quantity']} | "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | {repeat_text}"
            )
        lines.append(f"奖项总数：{self.total_prizes}")
        if self.has_repeat_winner_risk():
            lines.append("【风险提示】存在重复中奖的可能：部分奖项允许重复中奖，同一员工可能获得多个奖项。")
        else:
            lines.append("重复中奖风险：无")
        return lines

    def confirm(self):
        """Confirm the configuration so that the draw can start."""
        if not self._prizes:
            raise ConfigurationError("请至少配置一个奖项后再确认")
        self._confirmed = True
