"""Lottery rule configuration: prizes, weight rules and confirmation."""


WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

WEIGHT_RULE_HELP = (
    "均匀加权: 每位员工中奖概率相等\n"
    "积分加权: 中奖概率与参与积分成正比 (个体权重 = 个体积分 / 总积分)\n"
    "工龄加权: 中奖概率与在职月数成正比 (个体权重 = 个体在职月数 / 总在职月数)"
)


class LotteryConfig:
    """Stores the prize configuration for a lottery session."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置 {self.MAX_PRIZES} 个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")
        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        self.confirmed = False

    def move_prize(self, source_index: int, target_index: int) -> None:
        """Move a prize from source_index to target_index (0-based)."""
        if not (0 <= source_index < len(self.prizes)) or not (0 <= target_index < len(self.prizes)):
            raise ValueError("奖项序号超出范围")
        prize = self.prizes.pop(source_index)
        self.prizes.insert(target_index, prize)
        self.confirmed = False

    def remove_prize(self, index: int) -> None:
        if not (0 <= index < len(self.prizes)):
            raise ValueError("奖项序号超出范围")
        del self.prizes[index]
        self.confirmed = False

    @property
    def total_prizes(self) -> int:
        return len(self.prizes)

    @property
    def total_quantity(self) -> int:
        return sum(prize["quantity"] for prize in self.prizes)

    def repeat_winner_risk(self) -> bool:
        """A repeat winner is possible if a prize that allows repeats is drawn
        before at least one other prize (its winners stay in the pool)."""
        for index, prize in enumerate(self.prizes):
            if prize["allow_duplicate"] and index < len(self.prizes) - 1:
                return True
        return False

    def to_engine_prizes(self) -> list:
        """Prize dicts in draw order, as expected by LotteryEngine."""
        return [dict(prize) for prize in self.prizes]

    def confirm(self) -> None:
        if not self.prizes:
            raise ValueError("请至少添加一个奖项后再确认")
        self.confirmed = True

    def summary_text(self) -> str:
        lines = ["奖项规则摘要", f"奖项总数: {self.total_prizes}/{self.MAX_PRIZES}"]
        for position, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{position}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        risk = self.repeat_winner_risk()
        lines.append(f"存在重复中奖风险: {'是' if risk else '否'}")
        if risk:
            lines.append("提示: 允许重复中奖的奖项之后仍有其他奖项，同一员工可能获得多个奖项。")
        return "\n".join(lines)
