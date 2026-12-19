WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

WEIGHT_RULE_SHORT = {
    "equal": "Uniform",
    "score": "Points",
    "tenure": "Tenure",
}


class RuleError(ValueError):
    """Raised when a lottery rule is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes and their draw rules."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise RuleError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise RuleError("奖项名称已存在，奖项名称必须唯一。")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise RuleError("最多只能设置 5 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleError("权重规则无效，请选择 equal、score 或 tenure。")
        if not isinstance(allow_duplicate, bool):
            raise RuleError("是否允许重复中奖必须为布尔值。")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def reorder(self, new_order):
        """new_order: list of zero-based indices forming a permutation of current prizes."""
        if sorted(new_order) != list(range(len(self._prizes))):
            raise RuleError("顺序必须包含所有奖项的编号，且每个编号只能出现一次。")
        self._prizes = [self._prizes[i] for i in new_order]

    def prizes(self):
        return [dict(p) for p in self._prizes]

    def total_prizes(self):
        return len(self._prizes)

    def total_items(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible when a prize allows repeats and later prizes exist."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def order_lines(self):
        return [f"  {i}. {p['name']} (x{p['quantity']})" for i, p in enumerate(self._prizes, 1)]

    def summary_lines(self):
        lines = ["-- Rule Summary --"]
        for i, p in enumerate(self._prizes, 1):
            dup = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {i}. {p['name']} | items: {p['quantity']} | "
                f"weight: {WEIGHT_RULE_SHORT[p['weight_rule']]} | repeated wins: {dup}"
            )
        lines.append(f"Total prizes: {self.total_prizes()}")
        lines.append(f"Total winners to be drawn: {self.total_items()}")
        return lines

    def to_engine_prizes(self):
        return self.prizes()
