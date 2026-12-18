"""Interactive lottery rule configuration."""

from typing import Any, Dict, List, Optional

from utils.console import format_table

MAX_PRIZES = 5
WEIGHT_RULE_MENU = {
    "1": ("equal", "统一权重（每人概率相等）"),
    "2": ("score", "积分权重（概率正比于参与积分）"),
    "3": ("tenure", "工龄权重（概率正比于工龄）"),
}
WEIGHT_RULE_LABELS = {rule: label for rule, label in WEIGHT_RULE_MENU.values()}


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self):
        self.prizes: List[Dict[str, Any]] = []

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def configure(self) -> Optional[List[Dict[str, Any]]]:
        """Run the configuration loop.

        Returns the confirmed prize list (in draw order), or None if cancelled.
        """
        self.prizes = []
        print("\n===== 抽奖规则配置 =====")
        print("权重规则说明：")
        print("  统一权重：每位员工中奖概率相等。")
        print("  积分权重：中奖概率正比于参与积分，权重 = 个人积分 / 总积分。")
        print("  工龄权重：中奖概率正比于工龄，权重 = 个人工龄 / 总工龄。")
        while True:
            print("\n1. 添加奖项")
            print("2. 调整奖项顺序")
            print("3. 删除奖项")
            print("4. 查看规则摘要并确认")
            print("0. 取消")
            choice = self._ask("请选择：")
            if choice == "1":
                if len(self.prizes) >= MAX_PRIZES:
                    print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
                    continue
                prize = self._input_prize()
                if prize is not None:
                    self.prizes.append(prize)
            elif choice == "2":
                self._reorder()
            elif choice == "3":
                self._delete()
            elif choice == "4":
                if not self.prizes:
                    print("请至少添加一个奖项。")
                    continue
                self.show_summary()
                confirm = self._ask("确认以上规则并开始抽奖？(y/n)：").lower()
                if confirm in ("y", "yes", "是"):
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                print("无效选择，请重新输入。")

    def _input_prize(self) -> Optional[Dict[str, Any]]:
        existing = {p["name"] for p in self.prizes}
        name = self._ask("奖项名称：")
        if not name:
            print("奖项名称不能为空。")
            return None
        if name in existing:
            print(f"奖项名称 '{name}' 已存在，名称必须唯一。")
            return None

        qty_text = self._ask("奖项数量（正整数）：")
        if not (qty_text.isdigit() and int(qty_text) > 0):
            print("奖项数量必须为正整数。")
            return None
        quantity = int(qty_text)

        print("选择权重规则：")
        for key, (_, label) in WEIGHT_RULE_MENU.items():
            print(f"  {key}. {label}")
        rule_choice = self._ask("请输入编号：")
        if rule_choice not in WEIGHT_RULE_MENU:
            print("无效的权重规则编号。")
            return None
        weight_rule = WEIGHT_RULE_MENU[rule_choice][0]

        dup_text = self._ask("是否允许重复中奖？(y/n)：").lower()
        if dup_text in ("y", "yes", "是"):
            allow_duplicate = True
        elif dup_text in ("n", "no", "否"):
            allow_duplicate = False
        else:
            print("请输入 y 或 n。")
            return None

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self) -> None:
        if len(self.prizes) < 2:
            print("奖项数量不足，无法调整顺序。")
            return
        self._show_prize_list()
        idx_text = self._ask("请输入要调整的奖项序号：")
        if not (idx_text.isdigit() and 1 <= int(idx_text) <= len(self.prizes)):
            print("序号无效。")
            return
        idx = int(idx_text) - 1
        direction = self._ask("移动方向 (u=上移 / d=下移)：").lower()
        if direction == "u" and idx > 0:
            self.prizes[idx - 1], self.prizes[idx] = self.prizes[idx], self.prizes[idx - 1]
        elif direction == "d" and idx < len(self.prizes) - 1:
            self.prizes[idx + 1], self.prizes[idx] = self.prizes[idx], self.prizes[idx + 1]
        else:
            print("无法移动该奖项。")
            return
        print("奖项顺序已调整。")
        self._show_prize_list()

    def _delete(self) -> None:
        if not self.prizes:
            print("当前没有奖项。")
            return
        self._show_prize_list()
        idx_text = self._ask("请输入要删除的奖项序号：")
        if not (idx_text.isdigit() and 1 <= int(idx_text) <= len(self.prizes)):
            print("序号无效。")
            return
        removed = self.prizes.pop(int(idx_text) - 1)
        print(f"已删除奖项：{removed['name']}")

    def _show_prize_list(self) -> None:
        if not self.prizes:
            print("（暂无奖项）")
            return
        rows = [
            [i, p["name"], p["quantity"], WEIGHT_RULE_LABELS[p["weight_rule"]],
             "是" if p["allow_duplicate"] else "否"]
            for i, p in enumerate(self.prizes, start=1)
        ]
        print(format_table(["序号", "奖项", "数量", "权重规则", "允许重复中奖"], rows))

    def show_summary(self) -> None:
        """Print the rule summary and repeated-winner risk reminder."""
        print("\n----- 规则摘要 -----")
        self._show_prize_list()
        print(f"奖项总数：{len(self.prizes)}")
        print(f"计划抽取总人数：{sum(p['quantity'] for p in self.prizes)}")
        if self.has_repeat_risk(self.prizes):
            print("提醒：存在重复中奖风险。已允许重复中奖的奖项可能使同一员工获得多个奖项。")
        else:
            print("未检测到重复中奖风险。")

    @staticmethod
    def has_repeat_risk(prizes: List[Dict[str, Any]]) -> bool:
        """Repeated winners are possible when more than one prize exists and any allows repeats."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)
