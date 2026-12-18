"""Lottery rule configuration: prizes, ordering and validation."""

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "司龄加权",
}


class RuleConfig:
    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项。")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"奖项名称“{name}”已存在，奖项名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("名额数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("加权规则无效。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def move_prize(self, index, offset):
        """Move the prize at index by offset (-1 for up, +1 for down). Returns success."""
        target = index + offset
        if not (0 <= index < len(self._prizes)) or not (0 <= target < len(self._prizes)):
            return False
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        return True

    def remove_prize(self, index):
        if not (0 <= index < len(self._prizes)):
            return False
        del self._prizes[index]
        return True

    def has_repeat_risk(self):
        """True if any prize allows repeated winners, i.e. the same person may win more than once."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def to_engine_prizes(self):
        return self.prizes

    def summary_lines(self):
        lines = [f"奖项总数: {len(self._prizes)}（上限 {self.MAX_PRIZES}）", f"名额总数: {self.total_quantity()}"]
        for index, prize in enumerate(self._prizes, start=1):
            duplicate_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"  {index}. {prize['name']} | 名额: {prize['quantity']} | "
                f"加权规则: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | {duplicate_text}"
            )
        return lines
