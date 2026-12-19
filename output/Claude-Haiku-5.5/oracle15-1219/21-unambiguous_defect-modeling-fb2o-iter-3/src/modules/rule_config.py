"""Lottery rule configuration: prizes, weight rules and risk checks."""


class RuleConfigurator:
    """Holds the prize configuration and provides an interactive editor."""

    MAX_PRIZES = 5
    WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "统一权重",
        "score": "积分权重",
        "tenure": "工龄权重",
    }

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    @property
    def is_confirmed(self):
        return self.confirmed

    def total_prizes(self):
        return len(self.prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Validate and add a prize. Returns the stored prize dictionary."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称已存在: {name}")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能添加 {self.MAX_PRIZES} 个奖项")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in self.WEIGHT_LABELS:
            raise ValueError("权重规则必须为 equal / score / tenure 之一")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of zero-based indices."""
        if sorted(new_order) != list(range(len(self.prizes))):
            raise ValueError("新顺序必须包含所有奖项序号且不能重复")
        self.prizes = [self.prizes[i] for i in new_order]
        self.confirmed = False

    def risk_of_repeat_winners(self):
        """Repeat winners are possible when a prize allows repeats and prizes coexist."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def prizes_for_engine(self):
        """Return prize dictionaries in the format expected by LotteryEngine."""
        return [
            {
                "name": prize["name"],
                "quantity": prize["quantity"],
                "weight_rule": prize["weight_rule"],
                "allow_duplicate": prize["allow_duplicate"],
            }
            for prize in self.prizes
        ]

    def summary_text(self):
        lines = ["", "========== 抽奖规则摘要 =========="]
        if not self.prizes:
            lines.append("当前没有配置任何奖项。")
        else:
            lines.append("奖项列表（抽取顺序）:")
            for index, prize in enumerate(self.prizes, start=1):
                repeat_text = "是" if prize["allow_duplicate"] else "否"
                lines.append(
                    f"  {index}. {prize['name']} | 名额: {prize['quantity']} | "
                    f"权重: {self.WEIGHT_LABELS[prize['weight_rule']]} | "
                    f"允许重复中奖: {repeat_text}"
                )
        lines.append(f"奖项总数: {self.total_prizes()}")
        if self.risk_of_repeat_winners():
            lines.append("风险提示: 存在重复中奖风险，同一员工可能在多个奖项中中奖。")
        else:
            lines.append("风险提示: 无重复中奖风险。")
        return "\n".join(lines)

    def configure_interactive(self):
        """Interactive configuration loop. Returns True once the user confirms."""
        while True:
            print(self.summary_text())
            print("1. 添加奖项  2. 调整奖项顺序  3. 删除奖项  4. 确认规则并进入抽奖  0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._prompt_add_prize()
            elif choice == "2":
                self._prompt_reorder()
            elif choice == "3":
                self._prompt_remove()
            elif choice == "4":
                if not self.prizes:
                    print("请至少添加一个奖项后再确认。")
                    continue
                if self._prompt_confirm():
                    return True
            elif choice == "0":
                return False
            else:
                print("无效选项，请重新选择。")

    def _prompt_add_prize(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"最多只能添加 {self.MAX_PRIZES} 个奖项。")
            return
        name = input("请输入奖项名称: ").strip()
        quantity = self._read_positive_int("请输入奖项数量(正整数): ")
        print("权重规则: 1. 统一权重  2. 积分权重  3. 工龄权重")
        rule_choice = ""
        while rule_choice not in self.WEIGHT_CHOICES:
            rule_choice = input("请选择权重规则(1/2/3): ").strip()
        allow_text = ""
        while allow_text not in ("y", "n"):
            allow_text = input("是否允许重复中奖? (y/n): ").strip().lower()
        try:
            self.add_prize(name, quantity, self.WEIGHT_CHOICES[rule_choice], allow_text == "y")
            print("奖项添加成功。")
        except ValueError as exc:
            print(f"添加失败: {exc}")

    def _prompt_reorder(self):
        if len(self.prizes) < 2:
            print("奖项少于两个，无需调整顺序。")
            return
        text = input(f"请输入新的顺序(1-{len(self.prizes)}，逗号分隔，如 2,1): ").strip()
        try:
            order = [int(item.strip()) - 1 for item in text.split(",")]
            self.reorder(order)
            print("奖项顺序已更新。")
        except ValueError as exc:
            print(f"调整失败: {exc}")

    def _prompt_remove(self):
        if not self.prizes:
            print("当前没有可删除的奖项。")
            return
        text = input(f"请输入要删除的奖项序号(1-{len(self.prizes)}): ").strip()
        try:
            self.remove_prize(int(text) - 1)
            print("奖项已删除。")
        except ValueError as exc:
            print(f"删除失败: {exc}")

    def _prompt_confirm(self):
        if self.risk_of_repeat_winners():
            print("警告: 存在重复中奖风险。")
        answer = input("确认以上规则并开始抽奖? (y/n): ").strip().lower()
        if answer == "y":
            self.confirmed = True
            print("规则已确认。")
            return True
        return False

    @staticmethod
    def _read_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            print("请输入正整数。")
