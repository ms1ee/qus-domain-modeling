"""Lottery rule configuration: prizes, weighting rules and repeat-winner checks."""


class LotteryRules:
    """Holds the ordered list of prizes configured by the user."""

    MAX_PRIZES = 5
    WEIGHT_RULES = ("equal", "score", "tenure")
    WEIGHT_RULE_LABELS = {
        "equal": "Uniform weighting (equal chance)",
        "score": "Points-based weighting (inversely proportional to points)",
        "tenure": "Tenure-based weighting (proportional to length of employment)",
    }

    def __init__(self):
        self._prizes: list[dict] = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate) -> dict:
        """Add a prize after validating all fields. Returns a copy of the stored prize."""
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError("最多只能配置5个奖项")
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"奖项名称已存在：{name}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in self.WEIGHT_RULES:
            raise ValueError("权重规则无效，应为 equal / score / tenure")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize to a new position (0-based indexes)."""
        size = len(self._prizes)
        if not (0 <= from_index < size and 0 <= to_index < size):
            raise ValueError("奖项序号超出范围")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def get_prizes(self) -> list[dict]:
        """Return prizes in draw order as copies."""
        return [dict(prize) for prize in self._prizes]

    def count(self) -> int:
        return len(self._prizes)

    def has_repeat_risk(self) -> bool:
        """A repeated winner is possible if a prize after the first one allows duplicates."""
        return any(prize["allow_duplicate"] for prize in self._prizes[1:])

    def summary_lines(self) -> list[str]:
        """Return human-readable rule summary lines."""
        lines = ["Prize list (in draw order):"]
        if not self._prizes:
            lines.append("  (no prizes configured)")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"previous winners eligible: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        return lines
