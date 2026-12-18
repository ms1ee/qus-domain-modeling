"""Lottery rule configuration: prizes, weighting rules, ordering and summary."""

MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "统一权重（每人机会均等）",
    "score": "积分权重（概率与参与积分成反比）",
    "tenure": "任期权重（概率与在职月数成正比，权重=个体值/总值）",
}


class LotteryConfig:
    """Collects and validates prize configuration."""

    def __init__(self):
        self._prizes = []
        self.user_confirmed = False

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"奖项数量最多为 {MAX_PRIZES} 个。")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("奖项名称不能为空。")
        name = name.strip()
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def reorder(self, order):
        """Reorder prizes. `order` is a list of 1-based indices forming a permutation."""
        if sorted(order) != list(range(1, len(self._prizes) + 1)):
            raise ValueError("顺序必须包含每个奖项编号恰好一次。")
        self._prizes = [self._prizes[index - 1] for index in order]

    def has_repeat_risk(self):
        """Repeated winners are possible when a prize allows repeats and several prizes exist."""
        return len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes)

    def confirm(self):
        if not self._prizes:
            raise ValueError("至少需要配置一个奖项。")
        self.user_confirmed = True

    def summary_text(self):
        lines = ["========== 抽奖规则摘要 =========="]
        for position, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{position}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append("提醒：存在重复中奖风险，同一员工可能获得多个奖项。")
        else:
            lines.append("重复中奖风险：无")
        return "\n".join(lines)
