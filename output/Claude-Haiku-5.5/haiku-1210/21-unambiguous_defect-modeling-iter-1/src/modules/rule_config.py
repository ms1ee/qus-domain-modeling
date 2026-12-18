"""Lottery rule configuration: prizes, weight rules, draw order and risk checks."""


class RuleConfigError(Exception):
    """Raised when a prize configuration is invalid."""


class LotteryRuleConfig:
    """Holds the ordered list of prizes and the confirmation state of the rule."""

    MAX_PRIZES = 5
    WEIGHT_RULES = ("equal", "score", "tenure")
    WEIGHT_RULE_LABELS = {
        "equal": "统一权重（每人等概率）",
        "score": "积分权重（概率正比于参与积分）",
        "tenure": "工龄权重（概率正比于工龄）",
    }
    POSITION_COLORS = ("red", "blue", "green")

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip() if name is not None else ""
        if not name:
            raise RuleConfigError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise RuleConfigError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise RuleConfigError(f"奖项数量最多为 {self.MAX_PRIZES} 个。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise RuleConfigError("奖项数量必须为正整数。")
        if weight_rule not in self.WEIGHT_RULES:
            raise RuleConfigError("权重规则无效，请选择 统一权重 / 积分权重 / 工龄权重。")
        if not isinstance(allow_duplicate, bool):
            raise RuleConfigError("是否允许重复中奖必须为布尔值。")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
            "draw_order": 0,
            "display_color": "default",
        })
        self._refresh()
        self.confirmed = False

    def move_prize(self, index, direction):
        """Move the prize at 0-based index one step up (-1) or down (+1) in draw order."""
        if index < 0 or index >= len(self.prizes):
            raise RuleConfigError("奖项序号无效。")
        target = index + direction
        if direction not in (-1, 1):
            raise RuleConfigError("移动方向无效。")
        if target < 0 or target >= len(self.prizes):
            raise RuleConfigError("已经处于边界位置，无法继续移动。")
        self.prizes[index], self.prizes[target] = self.prizes[target], self.prizes[index]
        self._refresh()
        self.confirmed = False

    def total_prizes(self):
        return len(self.prizes)

    def has_repeat_winner_risk(self):
        """A duplicate-allowed prize that is not drawn last can produce repeated winners."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def get_draw_prizes(self):
        return [dict(p) for p in self.prizes]

    def confirm(self):
        if not self.prizes:
            raise RuleConfigError("请至少添加一个奖项后再确认规则。")
        self.confirmed = True

    def summary_text(self):
        lines = [
            "===== 抽奖规则摘要 =====",
            f"奖项总数: {self.total_prizes()} (上限 {self.MAX_PRIZES})",
            "抽奖顺序:",
        ]
        if not self.prizes:
            lines.append("  （尚未配置奖项）")
        for p in self.prizes:
            lines.append(
                f"  {p['draw_order']}. {p['name']} | 数量 {p['quantity']} | "
                f"权重: {self.WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"允许重复中奖: {'是' if p['allow_duplicate'] else '否'}")
        return "\n".join(lines)

    def _refresh(self):
        for position, prize in enumerate(self.prizes):
            prize["draw_order"] = position + 1
            prize["display_color"] = (
                self.POSITION_COLORS[position] if position < len(self.POSITION_COLORS) else "default")
