"""Lottery prize configuration and rule summary."""

MAX_PRIZES = 5
WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "every employee has an equal chance",
    "score": "probability proportional to participation points",
    "tenure": "probability proportional to length of employment",
}


class RuleError(ValueError):
    """Raised when a prize configuration is invalid."""


class LotteryRules:
    """Holds the ordered list of prizes configured for a lottery."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Returns a copy of the stored prize dictionary."""
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleError(f"最多只能设置 {MAX_PRIZES} 个奖项。")

        prize_name = str(name).strip() if name is not None else ""
        if not prize_name:
            raise RuleError("奖项名称不能为空。")
        if any(prize["name"] == prize_name for prize in self._prizes):
            raise RuleError(f"奖项名称 '{prize_name}' 已存在，名称必须唯一。")

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleError("奖项数量必须为正整数。")

        if weight_rule not in WEIGHT_RULES:
            raise RuleError("权重规则无效，必须为 equal / score / tenure 之一。")

        if not isinstance(allow_duplicate, bool):
            raise RuleError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": prize_name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise RuleError("奖项编号无效。")
        return self._prizes.pop(index)

    def reorder(self, order):
        """Reorder prizes. `order` is a permutation of 0-based indices."""
        if sorted(order) != list(range(len(self._prizes))):
            raise RuleError("排序无效：必须包含每个奖项编号且不能重复。")
        self._prizes = [self._prizes[index] for index in order]

    def get_prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(prize) for prize in self._prizes]

    def prize_count(self):
        return len(self._prizes)

    def total_quantity(self):
        return sum(prize["quantity"] for prize in self._prizes)

    def has_duplicate_risk(self):
        """Repeated winners are possible when more than one prize exists and
        at least one prize allows repeated wins."""
        return len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes)

    def get_summary(self):
        """Return the rule summary as text."""
        if not self._prizes:
            return "No prizes configured."

        lines = ["Prize list (in draw order):"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} "
                f"({WEIGHT_RULE_DESCRIPTIONS[prize['weight_rule']]}) | "
                f"repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)} / {MAX_PRIZES}")
        lines.append(f"Total number of items: {self.total_quantity()}")
        if self.has_duplicate_risk():
            lines.append(
                "WARNING: Repeated winners are possible. The same employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
