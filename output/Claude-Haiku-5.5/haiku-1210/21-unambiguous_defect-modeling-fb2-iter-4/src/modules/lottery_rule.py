"""Lottery rule configuration: prizes, weighting rules, order and repeat-winner risk."""

MAX_PRIZES = 5
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class LotteryRule:
    """Holds the configured prizes in draw order."""

    def __init__(self):
        self._prizes = []
        self.confirmed = False

    def prizes(self):
        return [dict(p) for p in self._prizes]

    def total_prizes(self):
        return len(self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError for invalid input."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("奖项名称不能为空。")
        name = name.strip()
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"奖项数量最多为 {MAX_PRIZES} 个。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖品数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("加权规则必须为 equal、score 或 tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def move_prize(self, from_position, to_position):
        """Move a prize from one 1-based position to another (changes draw order)."""
        count = len(self._prizes)
        for position in (from_position, to_position):
            if not isinstance(position, int) or position < 1 or position > count:
                raise ValueError(f"位置必须在 1 到 {count} 之间。")
        prize = self._prizes.pop(from_position - 1)
        self._prizes.insert(to_position - 1, prize)
        self.confirmed = False

    def has_repeat_winner_risk(self):
        """A repeat winner is possible when a prize that allows repeats is followed by another prize."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    def confirm(self):
        self.confirmed = True

    def summary_text(self):
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append(f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})")
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "yes" if prize["allow_duplicate"] else "no"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeated wins allowed: {repeat_text}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeat winners are possible. Winners of a prize that allows repeats "
                "may be drawn again in later prizes."
            )
        else:
            lines.append("No repeat-winner risk detected.")
        return "\n".join(lines)

    def to_engine_prizes(self):
        """Return prize dicts in the format expected by LotteryEngine.execute_lottery."""
        return [dict(p) for p in self._prizes]
