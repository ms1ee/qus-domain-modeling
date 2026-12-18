"""Lottery rule configuration: prizes, weight rules and repeat-winner risk."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (均匀加权)",
    "score": "Points-based weighting (积分加权)",
    "tenure": "Tenure-based weighting (在职时长加权)",
}


class RuleError(ValueError):
    """Raised when a prize configuration is invalid."""


class RuleConfigurator:
    """Maintains the ordered list of prizes for one lottery configuration."""

    def __init__(self):
        self._prizes = []

    @property
    def prize_count(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises RuleError if the configuration is invalid."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise RuleError("奖项名称不能为空。(Prize name cannot be empty.)")
        if any(p["name"] == clean_name for p in self._prizes):
            raise RuleError("奖项名称已存在，必须唯一。(Prize name must be unique.)")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleError(f"最多只能设置{MAX_PRIZES}个奖项。(Maximum {MAX_PRIZES} prizes.)")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleError("数量必须为正整数。(Quantity must be a positive integer.)")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleError("无效的权重规则。(Invalid weight rule.)")
        self._prizes.append(
            {
                "name": clean_name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )

    def remove_prize(self, index):
        if 0 <= index < len(self._prizes):
            del self._prizes[index]
            return True
        return False

    def move_prize(self, index, direction):
        """Move prize at index by direction (-1 up, +1 down)."""
        target = index + direction
        if not (0 <= index < len(self._prizes) and 0 <= target < len(self._prizes)):
            return False
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        return True

    def get_prizes(self):
        """Prizes in execution order, as dicts accepted by LotteryEngine."""
        return [dict(p) for p in self._prizes]

    def has_repeat_winner_risk(self):
        """A risk exists when a prize allowing repeats is followed by another prize,
        because its winners stay in the candidate pool for later prizes."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def get_summary_lines(self):
        lines = [f"----- 奖项列表 (Prizes: {len(self._prizes)}/{MAX_PRIZES}) -----"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
            return lines
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "允许/Yes" if prize["allow_duplicate"] else "不允许/No"
            lines.append(
                f"  {index}. {prize['name']} | 数量/Qty: {prize['quantity']} | "
                f"权重/Weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"重复中奖/Repeat: {repeat}"
            )
        lines.append(f"奖项总数/Total prizes: {len(self._prizes)}")
        if self.has_repeat_winner_risk():
            lines.append(
                "警告/Warning: 存在重复中奖风险 (risk of repeated winners across prizes)"
            )
        return lines
