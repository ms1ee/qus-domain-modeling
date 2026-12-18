"""Interactive lottery rule configuration."""

import re

from modules.models import (
    DISPLAY_COLORS,
    LotteryRule,
    Prize,
    WeightRuleType,
)


MAX_PRIZES = 5
_POSITIVE_INT_PATTERN = re.compile(r"^[0-9]+$")

WEIGHT_CHOICES = {
    "1": WeightRuleType.UNIFORM,
    "2": WeightRuleType.POINTS,
    "3": WeightRuleType.TENURE,
}


def detect_repeat_risk(prizes: list[Prize]) -> bool:
    """A repeated-winner risk exists when several prizes exist and at least
    one of them allows the same person to win again."""
    return len(prizes) > 1 and any(prize.repeat_winners_allowed for prize in prizes)


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self, input_func=input):
        self._input = input_func

    # ------------------------------------------------------------ configuration
    def configure(self) -> LotteryRule | None:
        prizes: list[Prize] = []
        print(f"最多可添加 {MAX_PRIZES} 个奖项。")
        while len(prizes) < MAX_PRIZES:
            if prizes and not self.ask_yes_no("是否继续添加奖项？(y/n): "):
                break
            prizes.append(self._ask_prize(prizes))

        if not prizes:
            return None

        self._refresh_orders(prizes)
        rule = LotteryRule(prizes=prizes)
        rule.repeated_winner_risk_detected = detect_repeat_risk(prizes)
        return rule

    def _ask_prize(self, existing: list[Prize]) -> Prize:
        name = self._ask_unique_name(existing)
        quantity = self._ask_positive_int("奖项名额（正整数）: ")
        weight_rule = self._ask_weight_rule()
        allow_repeat = self.ask_yes_no("是否允许重复中奖？(y/n): ")
        print(f"已添加奖项：{name}")
        return Prize(
            name=name,
            quantity=quantity,
            weight_rule=weight_rule,
            repeat_winners_allowed=allow_repeat,
        )

    def _ask_unique_name(self, existing: list[Prize]) -> str:
        while True:
            name = self._input("奖项名称（不可重复）: ").strip()
            if not name:
                print("奖项名称不能为空。")
                continue
            if any(prize.name == name for prize in existing):
                print("奖项名称已存在，请重新输入。")
                continue
            return name

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = self._input(prompt).strip()
            if _POSITIVE_INT_PATTERN.match(text) and int(text) > 0:
                return int(text)
            print("请输入正整数。")

    def _ask_weight_rule(self) -> WeightRuleType:
        print("加权规则:")
        print("  1. 统一加权（每位员工概率相同）")
        print("  2. 积分加权（概率正比于参与积分）")
        print("  3. 工龄加权（概率正比于工龄）")
        while True:
            choice = self._input("请选择加权规则 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice]
            print("无效选择，请输入 1、2 或 3。")

    def ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    # ------------------------------------------------------------ ordering
    @staticmethod
    def _refresh_orders(prizes: list[Prize]) -> None:
        for index, prize in enumerate(prizes):
            prize.draw_order = index + 1
            prize.display_color = DISPLAY_COLORS[index] if index < len(DISPLAY_COLORS) else "default"

    def adjust_order(self, rule: LotteryRule) -> None:
        """Let the user move prizes. Command format: m <from> <to>."""
        while True:
            print("当前抽奖顺序:")
            for prize in rule.prizes:
                print(f"  {prize.draw_order}. {prize.name}")
            answer = self._input(
                "调整顺序请输入 'm 原序号 新序号'，直接回车结束: "
            ).strip()
            if not answer:
                break
            parts = answer.split()
            if len(parts) != 3 or parts[0].lower() != "m" or not all(
                p.isdigit() for p in parts[1:]
            ):
                print("输入格式错误，请使用 'm 原序号 新序号'。")
                continue
            source, target = int(parts[1]), int(parts[2])
            total = len(rule.prizes)
            if not (1 <= source <= total and 1 <= target <= total):
                print(f"序号必须在 1 到 {total} 之间。")
                continue
            prize = rule.prizes.pop(source - 1)
            rule.prizes.insert(target - 1, prize)
            self._refresh_orders(rule.prizes)
        self._refresh_orders(rule.prizes)

    # ------------------------------------------------------------ summary
    def format_summary(self, rule: LotteryRule, employee_count: int | None = None) -> str:
        lines = ["=== 抽奖规则摘要 ===", "奖项列表（按抽奖顺序）:"]
        for prize in rule.prizes:
            repeat_text = "是" if prize.repeat_winners_allowed else "否"
            lines.append(
                f"  {prize.draw_order}. {prize.name} | 名额: {prize.quantity} | "
                f"加权规则: {prize.weight_rule.label} | 允许重复中奖: {repeat_text}"
            )
        lines.append(f"奖项总数: {rule.total_prizes}")
        if rule.repeated_winner_risk_detected:
            lines.append(
                "风险提示：存在重复中奖风险（允许重复中奖的奖项可能使同一员工在多个奖项中中奖）。"
            )
        else:
            lines.append("重复中奖风险：无")
        if employee_count is not None:
            total_quantity = sum(prize.quantity for prize in rule.prizes)
            if total_quantity > employee_count:
                lines.append(
                    "注意：总名额超过员工人数，部分奖项可能因候选人不足而终止。"
                )
        return "\n".join(lines)
