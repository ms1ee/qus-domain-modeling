"""Lottery rule configuration: prizes, weighting rules and repeated-winner risk."""


class PrizeConfigError(ValueError):
    """Raised when a prize configuration is invalid."""


WEIGHT_RULE_LABELS = {
    "equal": "均匀加权 (uniform)",
    "score": "积分加权 (points)",
    "tenure": "工龄加权 (tenure)",
}

WEIGHT_RULE_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryRule:
    """Holds the configured prizes and draw rules for a lottery session."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []
        self.confirmed_by_user = False

    @property
    def prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize to the configuration. Raises PrizeConfigError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise PrizeConfigError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self._prizes):
            raise PrizeConfigError(f"奖项名称 “{name}” 已存在，名称必须唯一。")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise PrizeConfigError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise PrizeConfigError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise PrizeConfigError("加权规则无效，请选择 equal / score / tenure 之一。")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
            "draw_order": len(self._prizes) + 1,
        })

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another, updating draw order."""
        count = len(self._prizes)
        if not (1 <= from_position <= count and 1 <= to_position <= count):
            raise PrizeConfigError("奖项序号超出范围。")
        prize = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, prize)
        for index, item in enumerate(self._prizes, start=1):
            item["draw_order"] = index

    def has_repeated_winner_risk(self):
        """A repeated-winner risk exists if any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def repeated_winner_warning(self):
        """Return a warning message about repeated winners, or None if there is no risk."""
        if not self.has_repeated_winner_risk():
            return None
        names = [prize["name"] for prize in self._prizes if prize["allow_duplicate"]]
        return (
            "【风险提示】存在重复中奖风险：以下奖项允许重复中奖，同一员工可能在多个奖项中中奖："
            + ", ".join(names)
        )

    def to_engine_prizes(self):
        """Return prizes in the dict format expected by LotteryEngine.execute_lottery."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self._prizes
        ]

    def summary_text(self):
        """Return a rule summary including the prize list, total prizes and risk reminder."""
        if not self._prizes:
            return "尚未配置任何奖项。"
        lines = ["=== 抽奖规则摘要 ==="]
        for prize in self._prizes:
            lines.append(
                f"  {prize['draw_order']}. {prize['name']} | 数量: {prize['quantity']} | "
                f"加权规则: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)}")
        lines.append(f"中奖总人次: {sum(prize['quantity'] for prize in self._prizes)}")
        warning = self.repeated_winner_warning()
        if warning:
            lines.append(warning)
        else:
            lines.append("未发现重复中奖风险。")
        return "\n".join(lines)

    def confirm(self):
        """Mark the rule configuration as confirmed by the user."""
        self.confirmed_by_user = True
