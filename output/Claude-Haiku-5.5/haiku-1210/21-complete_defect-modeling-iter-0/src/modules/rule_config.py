"""Lottery rule configuration: prizes, weight rules and repeat-win settings."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "均匀权重（Uniform weighting）",
    "score": "积分权重（Points-based weighting）",
    "tenure": "工龄权重（Tenure-based weighting）",
}


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class RuleConfig:
    """Holds the ordered list of prizes for a lottery."""

    def __init__(self) -> None:
        self._prizes: list[dict] = []
        self._confirmed = False

    @property
    def prizes(self) -> list[dict]:
        """Prizes in draw order (copies)."""
        return [dict(prize) for prize in self._prizes]

    @property
    def total_prizes(self) -> int:
        return len(self._prizes)

    @property
    def confirmed(self) -> bool:
        return self._confirmed

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        name = (name or "").strip()
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self._prizes):
            raise RuleConfigError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self._prizes) >= MAX_PRIZES:
            raise RuleConfigError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise RuleConfigError("权重规则无效。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        self._confirmed = False

    def remove_prize(self, index: int) -> None:
        self._check_index(index)
        del self._prizes[index]
        self._confirmed = False

    def move_prize(self, index: int, step: int) -> bool:
        """Move a prize by step (-1 up, +1 down). Returns True if the order changed."""
        self._check_index(index)
        target = index + step
        if target < 0 or target >= len(self._prizes):
            return False
        self._prizes[index], self._prizes[target] = self._prizes[target], self._prizes[index]
        self._confirmed = False
        return True

    def has_repeat_risk(self) -> bool:
        """A repeat-win risk exists when a prize allowing repeats is followed by other prizes."""
        return any(prize["allow_duplicate"] for prize in self._prizes[:-1])

    def summary(self) -> str:
        lines = ["==== 抽奖规则摘要 ===="]
        lines.append(f"奖项总数：{len(self._prizes)}")
        for position, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"  {position}. {prize['name']}：数量 {prize['quantity']}，"
                f"权重规则 {WEIGHT_RULE_LABELS[prize['weight_rule']]}，"
                f"{'允许' if prize['allow_duplicate'] else '不允许'}重复中奖"
            )
        if self.has_repeat_risk():
            lines.append("警告：存在重复中奖风险——允许重复中奖的奖项之后仍有其他奖项，"
                         "同一人可能在多个奖项中中奖。")
        else:
            lines.append("未发现重复中奖风险。")
        return "\n".join(lines)

    def confirm(self) -> None:
        if not self._prizes:
            raise RuleConfigError("请至少添加一个奖项后再确认。")
        self._confirmed = True

    def _check_index(self, index: int) -> None:
        if index < 0 or index >= len(self._prizes):
            raise RuleConfigError("奖项序号无效。")
