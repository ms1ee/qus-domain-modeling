"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes configured by the user."""

    MAX_PRIZES = MAX_PRIZES

    def __init__(self):
        self._prizes: list[dict] = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        name = (name or "").strip() if isinstance(name, str) else ""
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if any(p["name"] == name for p in self._prizes):
            raise RuleConfigError(f"奖项名称已存在：{name}")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能设置 {MAX_PRIZES} 个奖项。")

        if isinstance(quantity, bool):
            raise RuleConfigError("奖品数量必须为正整数。")
        try:
            qty = int(quantity)
        except (TypeError, ValueError):
            raise RuleConfigError("奖品数量必须为正整数。")
        if qty <= 0:
            raise RuleConfigError("奖品数量必须为正整数。")

        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("权重规则无效，请选择 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": qty,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        if not 0 <= index < len(self._prizes):
            raise RuleConfigError("奖项序号无效。")
        return self._prizes.pop(index)

    def move_prize(self, src: int, dst: int) -> None:
        n = len(self._prizes)
        if not (0 <= src < n and 0 <= dst < n):
            raise RuleConfigError("奖项序号无效。")
        prize = self._prizes.pop(src)
        self._prizes.insert(dst, prize)

    def get_prizes(self) -> list[dict]:
        return [dict(p) for p in self._prizes]

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when any prize allows repeat wins."""
        return any(p["allow_duplicate"] for p in self._prizes)

    def summary(self) -> str:
        lines = ["--- Rule summary ---", "Prize list (in draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for i, p in enumerate(self._prizes, start=1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {i}. {p['name']} | quantity: {p['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[p['weight_rule']]} | repeat winners: {repeat}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "Warning: some prizes allow repeated wins, so the same employee may win more than once."
            )
        else:
            lines.append("No repeated-winner risk: each employee can win at most one prize.")
        return "\n".join(lines)
