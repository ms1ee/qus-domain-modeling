WEIGHT_RULES = {
    "1": ("equal", "均匀加权（所有人概率相同）"),
    "2": ("score", "积分加权（概率与参与积分成反比）"),
    "3": ("tenure", "工龄加权（概率与工龄月数成正比）"),
}

RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class RuleConfig:
    """Holds the lottery prize configuration."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("奖项名称已存在，名称必须唯一")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in RULE_LABELS:
            raise ValueError("权重规则无效")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def move_prize(self, source, target):
        """Move a prize from position source to position target (1-based)."""
        count = len(self._prizes)
        if not (1 <= source <= count and 1 <= target <= count):
            raise ValueError("序号超出范围")
        prize = self._prizes.pop(source - 1)
        self._prizes.insert(target - 1, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible when a non-first prize allows duplicates."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def summary_text(self):
        lines = ["", "========== 抽奖规则摘要 =========="]
        lines.append(f"奖项总数：{len(self._prizes)}")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append("=====================================")
        return "\n".join(lines)

    def to_engine_prizes(self):
        return [dict(p) for p in self._prizes]
