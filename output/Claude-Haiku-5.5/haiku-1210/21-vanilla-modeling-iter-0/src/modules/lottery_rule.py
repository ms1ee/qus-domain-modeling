"""Lottery rule configuration: prizes, weight rules and rule summary."""

from datetime import datetime


class LotteryRule:
    """Holds the ordered list of prizes and the confirmation state."""

    MAX_PRIZES = 5
    WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_RULE_LABELS = {
        "equal": "均等权重 (uniform: every employee has equal chance)",
        "score": "积分权重 (points: probability proportional to participation points)",
        "tenure": "工龄权重 (tenure: probability proportional to months of employment)",
    }

    def __init__(self):
        self._prizes = []
        self.created_at = datetime.now()
        self.confirmed = False

    @property
    def prizes(self):
        """Return prizes in draw order as a list of dicts."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，奖项名称必须唯一。")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in self.WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })
        self.confirmed = False

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another 1-based position."""
        count = len(self._prizes)
        if not (1 <= from_position <= count and 1 <= to_position <= count):
            raise ValueError("奖项序号超出范围。")
        prize = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, prize)
        self.confirmed = False

    def clear(self):
        self._prizes = []
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """
        A repeat-winner risk exists when a prize that is followed by other prizes
        allows its winners to remain eligible (repeat wins allowed).
        """
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def total_items(self):
        return sum(p["quantity"] for p in self._prizes)

    def summary_text(self):
        lines = [
            "========== 抽奖规则摘要 ==========",
            f"奖项总数: {len(self._prizes)} / {self.MAX_PRIZES}",
            f"奖品总数: {self.total_items()}",
            "奖项列表（按抽奖顺序）:",
        ]
        for position, prize in enumerate(self._prizes, start=1):
            repeat_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"  {position}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {self.WEIGHT_RULE_LABELS[prize['weight_rule']]} | {repeat_text}"
            )
        lines.append("==================================")
        return "\n".join(lines)

    def confirm(self):
        if not self._prizes:
            raise ValueError("尚未配置任何奖项，无法确认规则。")
        self.confirmed = True
