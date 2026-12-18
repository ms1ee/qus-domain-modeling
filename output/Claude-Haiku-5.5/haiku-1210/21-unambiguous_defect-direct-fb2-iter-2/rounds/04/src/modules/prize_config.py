"""Lottery prize configuration: prize creation, validation, ordering and risk checks."""

WEIGHT_RULES = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MAX_PRIZES = 5


class PrizeConfigError(ValueError):
    """Raised for invalid prize configuration. The message is in Chinese."""


class PrizeConfig:
    """Holds the ordered list of prize configurations."""

    def __init__(self):
        self._prizes = []

    def __len__(self):
        return len(self._prizes)

    def prizes(self):
        """Return a copy of the ordered prize list."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Validate and add a prize; returns a copy of the added prize."""
        name = str(name).strip()
        if not name:
            raise PrizeConfigError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise PrizeConfigError(f"奖项名称已存在：{name}")
        if len(self._prizes) >= MAX_PRIZES:
            raise PrizeConfigError(f"最多只能设置{MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool):
            raise PrizeConfigError("奖项数量必须为正整数。")
        try:
            qty = int(quantity)
        except (TypeError, ValueError):
            raise PrizeConfigError("奖项数量必须为正整数。")
        if qty <= 0:
            raise PrizeConfigError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULES:
            raise PrizeConfigError("权重规则无效，应为：equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise PrizeConfigError("是否允许重复中奖必须为布尔值。")
        prize = {
            "name": name,
            "quantity": qty,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index):
        """Remove the prize at zero-based index and return it."""
        if not 0 <= index < len(self._prizes):
            raise PrizeConfigError("奖项序号无效。")
        return dict(self._prizes.pop(index))

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another."""
        n = len(self._prizes)
        if not (0 <= from_index < n and 0 <= to_index < n):
            raise PrizeConfigError("奖项序号无效。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def has_duplicate_risk(self):
        """True if repeated winners are possible across the configured prizes."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self):
        """Return the prize list and rule summary as text lines."""
        lines = [f"Total prizes: {len(self._prizes)} (maximum {MAX_PRIZES})"]
        if not self._prizes:
            lines.append("(no prizes configured)")
        for idx, p in enumerate(self._prizes, start=1):
            lines.append(
                f"{idx}. {p['name']} | items: {p['quantity']} | "
                f"weighting: {WEIGHT_RULES[p['weight_rule']]} | "
                f"repeated wins: {'allowed' if p['allow_duplicate'] else 'not allowed'}"
            )
        if self.has_duplicate_risk():
            lines.append("WARNING: Some prizes allow repeated wins, so the same employee "
                         "may win more than one prize.")
        return lines
