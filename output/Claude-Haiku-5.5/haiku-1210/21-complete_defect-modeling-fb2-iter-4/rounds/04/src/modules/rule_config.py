"""Lottery rule configuration: prizes, weighting rules, risk checks and confirmation."""

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
MAX_PRIZES = 5


class RuleConfig:
    """Stores the prize list and whether the configuration is confirmed."""

    def __init__(self) -> None:
        self.prizes: list[dict] = []
        self.confirmed: bool = False

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        """Add a prize after validating every field. Raises ValueError when invalid."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        """Remove the prize at a zero-based index."""
        if not 0 <= index < len(self.prizes):
            raise ValueError("奖项序号无效。")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Change the draw order of prizes (zero-based indices)."""
        if not (0 <= from_index < len(self.prizes) and 0 <= to_index < len(self.prizes)):
            raise ValueError("奖项序号无效。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self.confirmed = False

    def get_prizes(self) -> list[dict]:
        """Copy of the prize list in draw order."""
        return [dict(p) for p in self.prizes]

    def total_prizes(self) -> int:
        return len(self.prizes)

    def repeat_winner_risk(self) -> bool:
        """
        A repeat-winner risk exists when a prize that allows repeated wins is
        followed by at least one later prize, so its winners may win again.
        """
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def confirm(self) -> None:
        """Confirm the configuration so that the draw can start."""
        if not self.prizes:
            raise ValueError("请先至少配置一个奖项。")
        self.confirmed = True

    def summary_text(self) -> str:
        """Rule summary shown to the user."""
        lines = ["=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total prizes: {self.total_prizes()}")
        if self.repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Some winners of prizes that allow "
                "repeat wins may also win later prizes."
            )
        else:
            lines.append("Repeated winner risk: None")
        return "\n".join(lines)
