"""Lottery rule configuration: prizes, ordering and summary."""


class LotteryRule:
    """Holds the ordered list of prizes configured by the user."""

    MAX_PRIZES = 5
    WEIGHT_RULES = ("equal", "score", "tenure")
    WEIGHT_LABELS = {
        "equal": "统一权重（每人概率相同）",
        "score": "积分权重（概率正比于参与积分）",
        "tenure": "工龄权重（概率正比于工龄）",
    }

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self):
        return len(self._prizes)

    @property
    def repeat_winner_risk(self):
        """True when repeated winners are possible (repeat allowed and several prizes)."""
        return self.total_prizes > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, from_position, to_position):
        """Move a prize; positions are 1-based."""
        self._check_position(from_position)
        self._check_position(to_position)
        prize = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, prize)

    def remove_prize(self, position):
        self._check_position(position)
        self._prizes.pop(position - 1)

    def confirm(self):
        self.confirmed = True

    def summary_lines(self):
        lines = ["=== 抽奖规则摘要 ===", f"奖项总数: {self.total_prizes}"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"  {index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {self.WEIGHT_LABELS[prize['weight_rule']]} | {repeat_text}")
        if self.repeat_winner_risk:
            lines.append("风险提示：存在重复中奖的可能（已允许重复中奖且奖项多于 1 个），"
                         "同一员工可能在多个奖项中中奖。")
        else:
            lines.append("重复中奖风险：低。")
        return lines

    def as_engine_prizes(self):
        """Prize dicts in the format expected by LotteryEngine."""
        result = []
        for order, prize in enumerate(self._prizes, start=1):
            result.append({
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
                "order": order,
            })
        return result

    def _check_position(self, position):
        if not 1 <= position <= len(self._prizes):
            raise ValueError("序号超出范围。")
