"""Lottery rule configuration: prizes, weight rules, ordering and risk checks."""


WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Stores the ordered list of prizes configured by the user."""

    MAX_PRIZES = 5

    def __init__(self) -> None:
        self.prizes = []

    def is_full(self) -> bool:
        return len(self.prizes) >= self.MAX_PRIZES

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if self.is_full():
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，请选择 1/2/3。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        if not 0 <= index < len(self.prizes):
            raise ValueError("奖项序号无效。")
        return self.prizes.pop(index)

    def move_prize(self, from_index: int, to_index: int) -> None:
        count = len(self.prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def clear(self) -> None:
        self.prizes = []

    def get_prizes(self) -> list:
        """Return copies of the prize dicts in draw order."""
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self) -> bool:
        """A repeat is possible when a prize allowing repeats is followed by another prize,
        because its winners stay in the candidate pool for subsequent prizes."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def format_summary(self) -> str:
        lines = ["", "=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "Allowed" if prize["allow_duplicate"] else "Not allowed"
            lines.append(
                f"{index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weighting: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"Repeat wins: {repeat_text}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(
            "Note: winners of prizes that do not allow repeat wins are removed from the candidate pool."
        )
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Winners of prizes that allow repeat wins "
                "may win again in later prizes."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)
