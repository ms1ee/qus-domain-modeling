"""Lottery rule configuration: prizes, weight rules, repeat-win settings."""

from typing import Optional

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_OPTIONS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

WEIGHT_RULE_EXPLANATION = (
    "加权规则说明:\n"
    "  1. 均匀加权: 每位员工的中奖机会相等。\n"
    "  2. 积分加权: 中奖概率与参与积分成反比（积分越低，概率越高）。\n"
    "     个体权重 = 1/(积分+1) ÷ 所有候选人的 1/(积分+1) 之和。\n"
    "  3. 工龄加权: 中奖概率与在职月数成正比（工龄越长，概率越高）。\n"
    "     个体权重 = 个体在职月数 ÷ 所有候选人在职月数之和。"
)


class RuleConfigurator:
    """Holds the prize configuration for one lottery."""

    def __init__(self):
        self._prizes = []

    def add_prize(self, name: str, quantity: int, weight_rule: Optional[str],
                  allow_duplicate: bool) -> dict:
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("奖项名称已存在，名称必须唯一")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加{MAX_PRIZES}个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_OPTIONS:
            raise ValueError("加权规则无效，请选择 1(均匀)、2(积分)、3(工龄)")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "order": len(self._prizes) + 1,
        }
        self._prizes.append(prize)
        return dict(prize)

    def total_prizes(self) -> int:
        return len(self._prizes)

    def get_prizes(self) -> list:
        return [dict(p) for p in self._prizes]

    def reorder(self, new_order: list) -> None:
        """new_order is a 1-based list of current positions, e.g. [2, 1, 3]."""
        n = len(self._prizes)
        if sorted(new_order) != list(range(1, n + 1)):
            raise ValueError(f"顺序必须是 1 到 {n} 的一个完整排列")
        self._prizes = [self._prizes[i - 1] for i in new_order]
        for position, prize in enumerate(self._prizes, start=1):
            prize["order"] = position

    def has_repeat_risk(self) -> bool:
        return any(p["allow_duplicate"] for p in self._prizes)

    def summary_lines(self) -> list:
        lines = [f"奖项总数: {len(self._prizes)}"]
        for prize in self._prizes:
            repeat_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"  第{prize['order']}奖项: {prize['name']} | 数量 {prize['quantity']} | "
                f"加权 {WEIGHT_RULE_OPTIONS[prize['weight_rule']]} | {repeat_text}")
        return lines
