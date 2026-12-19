"""Lottery rule configuration: prizes, weighting rules and repeat-win risk checks."""


class RuleConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


MAX_PRIZES = 5
VALID_WEIGHT_RULES = ("equal", "score", "tenure")
WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class RuleConfig:
    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise RuleConfigError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能配置{MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数。")
        if weight_rule not in VALID_WEIGHT_RULES:
            raise RuleConfigError("权重规则无效，必须为 equal / score / tenure 之一。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self.prizes):
            raise RuleConfigError("奖项序号无效。")
        return self.prizes.pop(index)

    def reorder(self, order):
        """Reorder prizes. `order` is a list of zero-based indices forming a permutation."""
        if sorted(order) != list(range(len(self.prizes))):
            raise RuleConfigError("顺序无效，请输入每个奖项序号恰好一次。")
        self.prizes = [self.prizes[i] for i in order]

    def to_engine_prizes(self):
        return [dict(prize) for prize in self.prizes]

    def repeat_risk_warnings(self, employee_count):
        warnings = []
        if any(prize["allow_duplicate"] for prize in self.prizes) and len(self.prizes) > 1:
            warnings.append("存在允许重复中奖的奖项，同一员工可能在多个奖项中重复中奖。")
        total_quantity = sum(prize["quantity"] for prize in self.prizes)
        if total_quantity > employee_count:
            warnings.append(
                f"奖项总名额({total_quantity})超过员工人数({employee_count})，存在重复中奖或抽取失败的风险。"
            )
        return warnings

    def summary_text(self):
        lines = ["==== 抽奖规则汇总 ===="]
        if not self.prizes:
            lines.append("（尚未配置奖项）")
        for index, prize in enumerate(self.prizes, start=1):
            dup = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | 重复中奖: {dup}"
            )
        lines.append(f"奖项总数: {len(self.prizes)}/{MAX_PRIZES}")
        return "\n".join(lines)
