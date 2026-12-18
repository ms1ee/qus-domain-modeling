"""Lottery rule configuration: prizes, ordering and duplicate-risk checks."""

MAX_PRIZES = 5

RULE_LABELS = {
    "equal": "均等权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class RuleConfig:
    """Stores the configured prizes for a lottery."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(p) for p in self._prizes]

    def clear(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field."""
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加 {MAX_PRIZES} 个奖项")
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in RULE_LABELS:
            raise ValueError("权重规则必须为 equal / score / tenure 之一")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, from_index, to_index):
        """Move a prize from one 0-based position to another."""
        if not (0 <= from_index < len(self._prizes)) or not (0 <= to_index < len(self._prizes)):
            raise ValueError("奖项序号超出范围")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_duplicate_risk(self, total_employees=None):
        """Return True if repeated winners are possible under the configuration."""
        if any(p["allow_duplicate"] for p in self._prizes) and len(self._prizes) > 1:
            return True
        if total_employees is not None:
            total_items = sum(p["quantity"] for p in self._prizes)
            if total_items > total_employees:
                return True
        return False

    def summary(self, total_employees=None):
        """Return the rule summary text."""
        lines = ["========== 抽奖规则摘要 =========="]
        if not self._prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)
        for i, p in enumerate(self._prizes, 1):
            lines.append(
                f"{i}. {p['name']} | 数量: {p['quantity']} | "
                f"权重规则: {RULE_LABELS[p['weight_rule']]} | "
                f"允许重复中奖: {'是' if p['allow_duplicate'] else '否'}")
        lines.append(f"奖项总数: {len(self._prizes)} / {MAX_PRIZES}")
        if self.has_duplicate_risk(total_employees):
            lines.append("警告：存在重复中奖风险（同一员工可能获得多个奖项）。")
        else:
            lines.append("未发现重复中奖风险。")
        return "\n".join(lines)
