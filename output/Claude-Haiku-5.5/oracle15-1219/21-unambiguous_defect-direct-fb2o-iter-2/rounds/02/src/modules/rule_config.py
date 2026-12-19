"""Lottery rule configuration: prizes, weighting rules and summary."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class RuleConfigurator:
    """Stores and validates the prize configuration."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name: str, quantity: int, weight_rule: str,
                  allow_duplicate: bool) -> dict:
        """Add a prize after validating all fields. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置{MAX_PRIZES}个奖项。")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        """Remove the prize at 0-based index and return it."""
        self._check_index(index)
        return dict(self._prizes.pop(index))

    def move_prize(self, index: int, direction: int) -> bool:
        """Move prize at 0-based index up (direction=-1) or down (direction=1).

        Returns True if the prize was moved, False if it is already at the edge.
        """
        self._check_index(index)
        if direction not in (-1, 1):
            raise ValueError("方向必须为上移(-1)或下移(1)。")
        target = index + direction
        if target < 0 or target >= len(self._prizes):
            return False
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        return True

    def clear(self) -> None:
        self._prizes = []

    def get_prizes(self) -> list:
        """Return a copy of the prize list in draw order."""
        return [dict(p) for p in self._prizes]

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when more than one prize exists and
        at least one prize allows repeated wins."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def _check_index(self, index: int) -> None:
        if not isinstance(index, int) or index < 0 or index >= len(self._prizes):
            raise ValueError("奖项序号无效。")

    def build_summary(self) -> str:
        """Return a human-readable summary of the rule configuration."""
        lines = ["", "========== 抽奖规则摘要 =========="]
        if not self._prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)

        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}")

        total_quantity = sum(p["quantity"] for p in self._prizes)
        lines.append(f"奖项总数: {len(self._prizes)}")
        lines.append(f"计划中奖总人次: {total_quantity}")
        if self.has_repeat_risk():
            lines.append("[提醒] 存在重复中奖风险：允许重复中奖的奖项可能使同一员工在多个奖项中中奖。")
        else:
            lines.append("重复中奖风险：无")
        lines.append("=" * 34)
        return "\n".join(lines)
