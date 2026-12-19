"""Lottery rule configuration: prizes, weighting rules, duplicate policy."""


class LotteryConfig:
    """Holds the ordered list of prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "equal": "Uniform weighting (每人等概率)",
        "score": "Points-based weighting (积分越低权重越高)",
        "tenure": "Tenure-based weighting (在司月数越长权重越高)",
    }

    def __init__(self):
        self.prizes = []

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        """Add a prize after validating all of its settings."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 “{name}” 已存在，名称必须唯一。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能添加 {self.MAX_PRIZES} 个奖项。")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        return prize

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Change the drawing order of prizes (0-based indexes)."""
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise ValueError("序号超出范围。")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def to_engine_prizes(self) -> list:
        """Return prizes in the format expected by LotteryEngine.execute_lottery."""
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self) -> bool:
        """A repeated winner is possible when a prize after the first one allows duplicates."""
        return any(p["allow_duplicate"] for p in self.prizes[1:])

    def summary(self) -> str:
        """Human-readable rule summary."""
        lines = ["========== 抽奖规则摘要 =========="]
        for index, prize in enumerate(self.prizes, start=1):
            rule = self.WEIGHT_RULES[prize["weight_rule"]]
            dup = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"  {index}. {prize['name']} | 数量：{prize['quantity']} | 权重：{rule} | {dup}"
            )
        lines.append(f"奖项总数：{len(self.prizes)}")
        if self.has_repeat_risk():
            lines.append("提示：存在重复中奖风险（后续奖项允许重复中奖，同一人可能多次获奖）。")
        lines.append("=================================")
        return "\n".join(lines)
