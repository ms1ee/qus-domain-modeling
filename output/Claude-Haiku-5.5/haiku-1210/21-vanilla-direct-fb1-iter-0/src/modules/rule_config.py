"""Lottery rule (prize) configuration."""

MAX_PRIZES = 5
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Holds the configured prizes for a lottery."""

    def __init__(self):
        self._prizes: list[dict] = []

    @property
    def prizes(self) -> list[dict]:
        """Return a copy of the prize list in draw order."""
        return [dict(prize) for prize in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Add a prize after validating its configuration."""
        prize_name = str(name).strip()
        if not prize_name:
            raise ValueError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if any(prize["name"] == prize_name for prize in self._prizes):
            raise ValueError(f"奖项名称 '{prize_name}' 已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")

        self._prizes.append({
            "name": prize_name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def remove_prize(self, index: int) -> None:
        """Remove the prize at a 0-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("奖项序号无效。")
        del self._prizes[index]

    def move_prize(self, source: int, destination: int) -> None:
        """Move a prize from one 0-based position to another."""
        size = len(self._prizes)
        if not (0 <= source < size and 0 <= destination < size):
            raise ValueError("奖项序号无效。")
        prize = self._prizes.pop(source)
        self._prizes.insert(destination, prize)

    def has_repeat_risk(self) -> bool:
        """True if repeated winners are possible across prizes."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self) -> list[str]:
        """Return human-readable lines describing the rule configuration."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self._prizes, 1):
            repeat = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"{index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | Repeat wins: {repeat}"
            )
        lines.append(f"Total prizes: {len(self._prizes)} / {MAX_PRIZES}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible because some prizes allow repeat wins."
            )
        return lines
