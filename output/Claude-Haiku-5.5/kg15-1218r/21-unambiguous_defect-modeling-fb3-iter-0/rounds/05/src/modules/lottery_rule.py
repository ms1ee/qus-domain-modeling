"""Lottery rule configuration: prizes, weighting rules and rule summary."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "every employee has an equal chance",
    "score": "probability proportional to participation points",
    "tenure": "probability proportional to length of employment (months)",
}


class LotteryRuleConfigurator:
    """Holds the configured prizes and the user's confirmation state."""

    def __init__(self):
        self.prizes = []
        self.user_confirmed = False

    @property
    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置{MAX_PRIZES}个奖项。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError("奖项名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项名额必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "draw_order": len(self.prizes) + 1,
        }
        self.prizes.append(prize)
        return prize

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based current positions."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("顺序必须包含每个奖项编号一次。")
        self.prizes = [self.prizes[i - 1] for i in new_order]
        for index, prize in enumerate(self.prizes, start=1):
            prize["draw_order"] = index

    def has_repeat_winner_risk(self):
        """Repeated winners are possible when any prize allows repeat wins."""
        return any(p["allow_duplicate"] for p in self.prizes)

    def confirm(self):
        """Mark the rule set as confirmed by the user."""
        if not self.prizes:
            raise ValueError("至少需要配置一个奖项。")
        self.user_confirmed = True

    def summary_text(self):
        """Human-readable rule summary."""
        lines = ["", "=== Lottery Rule Summary ===", f"Total prizes: {self.total_prizes}"]
        for prize in self.prizes:
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {prize['draw_order']}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        lines.append("Weighting rules:")
        for key, label in WEIGHT_RULE_LABELS.items():
            lines.append(f"  - {label}: {WEIGHT_RULE_DESCRIPTIONS[key]}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible because some prizes allow repeat wins."
            )
        else:
            lines.append("No repeated-winner risk: each employee can win at most one prize.")
        return "\n".join(lines)
