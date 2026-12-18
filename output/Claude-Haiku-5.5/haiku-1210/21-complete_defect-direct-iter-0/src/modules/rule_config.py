MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "equal": "统一权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class RuleConfigurator:
    """Holds the ordered list of prizes and their draw rules."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖品数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_OPTIONS:
            raise ValueError("权重规则无效，应为 equal / score / tenure 之一。")
        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )
        return self.prizes[-1]

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        return self.prizes.pop(index)

    def move_prize(self, index, new_index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("原奖项序号无效。")
        if new_index < 0 or new_index >= len(self.prizes):
            raise ValueError("目标序号无效。")
        prize = self.prizes.pop(index)
        self.prizes.insert(new_index, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible if an earlier prize allows duplicates
        and at least one later prize exists."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def summary_lines(self):
        lines = [f"奖项总数: {len(self.prizes)} / {MAX_PRIZES}"]
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"  {index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_OPTIONS[prize['weight_rule']]} | 重复中奖: {repeat_text}"
            )
        if self.has_repeat_risk():
            lines.append(
                "警告：存在重复中奖风险。前面的奖项允许重复中奖，同一员工可能在后续奖项中再次中奖。"
            )
        else:
            lines.append("未检测到重复中奖风险。")
        return lines

    def to_engine_prizes(self):
        return [dict(prize) for prize in self.prizes]
