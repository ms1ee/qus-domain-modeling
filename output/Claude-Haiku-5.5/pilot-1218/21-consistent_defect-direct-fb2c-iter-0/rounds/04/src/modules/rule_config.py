"""Lottery rule configuration: prizes, weighting rules and order adjustment."""


class RuleConfigurator:
    """Interactive configuration of prizes for the lottery."""

    MAX_PRIZES = 5
    RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "均匀加权（每人概率相等）",
        "score": "积分加权（概率与参与积分成反比）",
        "tenure": "工龄加权（概率与在职月数成正比）",
    }

    def __init__(self, input_func=input):
        self._input = input_func
        self.prizes = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def configure(self):
        """Run the interactive configuration.

        Returns a list of prize dicts (name, quantity, weight_rule, allow_duplicate)
        once the user confirms, or None if the user cancels.
        """
        self._print_explanation()
        while True:
            self._show_prizes()
            print("请选择操作：")
            print("  1) 添加奖项")
            print("  2) 调整奖项顺序")
            print("  3) 删除奖项")
            print("  4) 完成配置并查看规则摘要")
            print("  0) 取消抽奖配置")
            choice = self._ask("请输入选项：")

            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._adjust_order()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                if not self.prizes:
                    print("至少需要配置一个奖项。")
                    continue
                print(self.summary())
                if self.has_repeat_risk():
                    print("警告：存在重复中奖风险（部分奖项允许重复中奖，同一员工可能获得多个奖项）。")
                confirm = self._ask("确认规则并进入抽奖流程？(y/n)：").lower()
                if confirm == "y":
                    return self.get_prizes()
            elif choice == "0":
                confirm = self._ask("确定取消抽奖配置？(y/n)：").lower()
                if confirm == "y":
                    return None
            else:
                print("无效选项，请重新输入。")

    def get_prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(prize) for prize in self.prizes]

    def has_repeat_risk(self):
        """Return True if repeated winners are possible."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def summary(self):
        """Return the rule summary text."""
        lines = ["\n========== 抽奖规则摘要 =========="]
        for index, prize in enumerate(self.prizes, start=1):
            dup_text = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"{index}. {prize['name']} | 名额：{prize['quantity']} | "
                f"权重规则：{self.RULE_LABELS[prize['weight_rule']]} | 重复中奖：{dup_text}"
            )
        lines.append(f"奖项总数：{len(self.prizes)}")
        lines.append(f"重复中奖风险：{'是' if self.has_repeat_risk() else '否'}")
        lines.append("===================================")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _print_explanation(self):
        print("\n---------- 权重规则说明 ----------")
        print("1) 均匀加权：每位员工中奖概率相等。")
        print("2) 积分加权：中奖概率与参与积分成反比。")
        print("3) 工龄加权：中奖概率与在职月数成正比。")
        print("   个体权重 = 个体指标值 / 全体指标总值")
        print("----------------------------------\n")

    def _show_prizes(self):
        if not self.prizes:
            print("（当前暂无奖项）")
            return
        print("\n当前奖项（抽奖顺序）：")
        for index, prize in enumerate(self.prizes, start=1):
            dup_text = "允许" if prize["allow_duplicate"] else "不允许"
            print(
                f"  {index}. {prize['name']} | 名额：{prize['quantity']} | "
                f"权重：{self.RULE_LABELS[prize['weight_rule']]} | 重复中奖：{dup_text}"
            )
        print()

    def _add_prize(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"最多只能添加 {self.MAX_PRIZES} 个奖项。")
            return

        name = self._ask("请输入奖项名称：")
        if not name:
            print("奖项名称不能为空。")
            return
        if any(p["name"] == name for p in self.prizes):
            print("奖项名称已存在，名称必须唯一。")
            return

        quantity = None
        while quantity is None:
            text = self._ask("请输入名额（正整数）：")
            try:
                value = int(text)
                if value > 0:
                    quantity = value
                else:
                    print("名额必须为正整数。")
            except ValueError:
                print("名额必须为正整数。")

        print("请选择权重规则：")
        print("  1) 均匀加权")
        print("  2) 积分加权")
        print("  3) 工龄加权")
        weight_rule = None
        while weight_rule is None:
            choice = self._ask("请输入选项 (1/2/3)：")
            weight_rule = self.RULE_CHOICES.get(choice)
            if weight_rule is None:
                print("无效选项，请输入 1、2 或 3。")

        allow_duplicate = None
        while allow_duplicate is None:
            choice = self._ask("是否允许重复中奖？(y/n)：").lower()
            if choice in ("y", "yes", "是"):
                allow_duplicate = True
            elif choice in ("n", "no", "否"):
                allow_duplicate = False
            else:
                print("请输入 y 或 n。")

        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        print(f"已添加奖项：{name}")

    def _adjust_order(self):
        if len(self.prizes) < 2:
            print("奖项数量不足，无需调整顺序。")
            return
        self._show_prizes()
        text = self._ask("请输入新的顺序（用逗号分隔的序号，例如 2,1,3）：")
        try:
            order = [int(x.strip()) for x in text.split(",")]
        except ValueError:
            print("输入格式错误。")
            return
        expected = list(range(1, len(self.prizes) + 1))
        if sorted(order) != expected:
            print("顺序必须包含所有奖项序号且不能重复。")
            return
        self.prizes = [self.prizes[i - 1] for i in order]
        print("奖项顺序已更新。")

    def _remove_prize(self):
        if not self.prizes:
            print("当前没有可删除的奖项。")
            return
        self._show_prizes()
        text = self._ask("请输入要删除的奖项序号：")
        try:
            index = int(text)
        except ValueError:
            print("序号必须为整数。")
            return
        if not 1 <= index <= len(self.prizes):
            print("序号超出范围。")
            return
        removed = self.prizes.pop(index - 1)
        print(f"已删除奖项：{removed['name']}")
