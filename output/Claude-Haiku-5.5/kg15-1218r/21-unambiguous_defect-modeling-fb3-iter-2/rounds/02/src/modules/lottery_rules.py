"""Lottery rule configuration: prizes, weighting rules, repeat-win policy."""

from dataclasses import dataclass

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


@dataclass
class PrizeRule:
    """A configured prize."""

    name: str
    quantity: int
    weight_rule: str
    allow_duplicate: bool
    draw_order: int


class LotteryRuleConfig:
    """Holds the configured prizes and the confirmation state."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize.name.lower() == name.lower() for prize in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，必须唯一。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效。")
        self.prizes.append(
            PrizeRule(name, quantity, weight_rule, bool(allow_duplicate), len(self.prizes) + 1)
        )
        self.confirmed = False

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号超出范围。")
        del self.prizes[index]
        self._renumber()
        self.confirmed = False

    def move_prize(self, from_index, to_index):
        """Move a prize (0-based indexes) to change the draw order."""
        total = len(self.prizes)
        if not (0 <= from_index < total) or not (0 <= to_index < total):
            raise ValueError("奖项序号超出范围。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self._renumber()
        self.confirmed = False

    def _renumber(self):
        for position, prize in enumerate(self.prizes, start=1):
            prize.draw_order = position

    def total_prizes(self):
        return len(self.prizes)

    def has_repeat_winner_risk(self):
        """True when a prize after the first one allows repeated wins (earlier winners may win again)."""
        return any(prize.allow_duplicate for prize in self.prizes[1:])

    def summary_text(self):
        lines = ["", "=== Lottery Rule Summary ==="]
        for prize in sorted(self.prizes, key=lambda p: p.draw_order):
            lines.append(
                f"  {prize.draw_order}. {prize.name} | quantity: {prize.quantity} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize.weight_rule]} | "
                f"repeat wins: {'allowed' if prize.allow_duplicate else 'not allowed'}"
            )
        lines.append(f"Total prizes: {self.total_prizes()}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible because some prizes allow repeat wins."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    def confirm(self):
        if not self.prizes:
            raise ValueError("请至少配置一个奖项后再确认。")
        self.confirmed = True

    def to_engine_format(self):
        """Prize dicts in draw order, as expected by LotteryEngine."""
        return [
            {
                "name": prize.name,
                "quantity": prize.quantity,
                "weight_rule": prize.weight_rule,
                "allow_duplicate": prize.allow_duplicate,
            }
            for prize in sorted(self.prizes, key=lambda p: p.draw_order)
        ]
