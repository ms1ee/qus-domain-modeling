"""Lottery rule configuration: prizes, weight rules and repeat-win settings."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "均等权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Stores the ordered list of prizes.

    Each prize is a dict with keys:
      "name" (unique str), "quantity" (positive int),
      "weight_rule" ("equal" | "score" | "tenure"),
      "allow_duplicate" (bool).
    """

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(prize) for prize in self._prizes]

    def has_prizes(self):
        return bool(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("权重规则无效，可选：equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        self._check_index(index)
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move the prize at from_index to to_index (0-based)."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners can only occur when at least two prizes allow duplicates."""
        return sum(1 for prize in self._prizes if prize["allow_duplicate"]) >= 2

    def summary_text(self, employee_count=None):
        lines = ["", "==== 抽奖规则摘要 ===="]
        if not self._prizes:
            lines.append("（暂无奖项）")
        for index, prize in enumerate(self._prizes, start=1):
            dup = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"{index}. {prize['name']} | 数量 {prize['quantity']} | "
                f"权重 {WEIGHT_RULE_LABELS[prize['weight_rule']]} | {dup}"
            )
        lines.append(f"奖项总数：{len(self._prizes)}")
        lines.append(f"计划抽取人次：{self.total_quantity()}")

        if employee_count is not None and not self.has_repeat_risk():
            if self.total_quantity() > employee_count:
                lines.append(
                    "[警告] 奖项总人数超过名单人数，部分奖项可能因候选人不足而无法抽取。"
                )
        if self.has_repeat_risk():
            lines.append(
                "[风险提示] 存在重复中奖风险：多个奖项允许重复中奖，同一人可能获得多个奖项。"
            )
        lines.append("")
        return "\n".join(lines)

    def _check_index(self, index):
        if not isinstance(index, int) or index < 0 or index >= len(self._prizes):
            raise RuleConfigError("奖项序号无效。")
