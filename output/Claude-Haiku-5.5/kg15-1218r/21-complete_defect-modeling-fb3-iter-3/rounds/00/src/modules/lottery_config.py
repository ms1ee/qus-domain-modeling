"""Lottery rule configuration: prizes, weight rules, risk checks."""


MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryConfigurator:
    """Holds the prize configuration of one lottery."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    @property
    def prizes(self):
        """A copy of the configured prize list (in draw order)."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize to the configuration after validation."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置{MAX_PRIZES}个奖项。")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError("奖项名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效。")

        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
                "order": len(self._prizes) + 1,
            }
        )
        self.confirmed = False

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another."""
        if not (0 <= from_index < len(self._prizes)) or not (0 <= to_index < len(self._prizes)):
            raise ValueError("奖项序号超出范围。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)
        self._refresh_order()

    def _refresh_order(self):
        for position, prize in enumerate(self._prizes, start=1):
            prize["order"] = position

    def has_repeat_winner_risk(self):
        """Repeat-winner risk exists when several prizes exist and any allows repeats."""
        return len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes)

    def to_engine_prizes(self):
        """Return prize dicts in the format expected by LotteryEngine."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self._prizes
        ]

    def build_summary(self):
        """Return the rule summary text."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)

        for prize in self._prizes:
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                "  {order}. {name} | quantity: {quantity} | weighting: {rule} | repeat wins: {repeat}".format(
                    order=prize["order"],
                    name=prize["name"],
                    quantity=prize["quantity"],
                    rule=WEIGHT_RULE_LABELS[prize["weight_rule"]],
                    repeat=repeat_text,
                )
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        return "\n".join(lines)
