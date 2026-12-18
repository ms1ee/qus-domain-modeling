"""Lottery rule configuration and interactive configurator."""

MAX_PRIZES = 5

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}

WEIGHT_RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfig:
    """Stores prize configuration and validates it."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def get_prizes(self):
        return self.prizes

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError("奖项名称已存在，请使用唯一名称")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置{MAX_PRIZES}个奖项")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def remove_prize(self, index):
        if not 0 <= index < len(self._prizes):
            raise ValueError("奖项序号无效")
        del self._prizes[index]

    def move_prize(self, from_index, to_index):
        n = len(self._prizes)
        if not (0 <= from_index < n and 0 <= to_index < n):
            raise ValueError("奖项序号无效")
        item = self._prizes.pop(from_index)
        self._prizes.insert(to_index, item)

    def total_quantity(self):
        return sum(p["quantity"] for p in self._prizes)

    def has_repeat_risk(self):
        """Repeated winners are possible when repeats are allowed and multiple prizes exist."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self):
        lines = ["=== 抽奖规则摘要 ==="]
        if not self._prizes:
            lines.append("（尚未配置任何奖项）")
            return "\n".join(lines)
        for i, p in enumerate(self._prizes, 1):
            lines.append(
                f"{i}. {p['name']} | 数量: {p['quantity']} | "
                f"权重规则: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"允许重复中奖: {'是' if p['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)}/{MAX_PRIZES}")
        lines.append(f"中奖名额总数: {self.total_quantity()}")
        if self.has_repeat_risk():
            lines.append("警告：存在重复中奖风险，允许重复中奖的奖项可能使同一员工获得多个奖项。")
        else:
            lines.append("重复中奖风险：无")
        return "\n".join(lines)


class RuleConfigurator:
    """Interactive console flow for configuring prizes."""

    MENU_TEXT = (
        "\n=== 抽奖规则配置 ===\n"
        "1. 添加奖项\n"
        "2. 删除奖项\n"
        "3. 调整奖项顺序\n"
        "4. 查看规则摘要\n"
        "5. 确认规则并开始抽奖\n"
        "0. 返回主菜单"
    )

    def __init__(self, rule_config=None, input_func=input, output_func=print):
        self.rule_config = rule_config or RuleConfig()
        self._input = input_func
        self._print = output_func

    def configure(self):
        """Run the configuration loop. Returns prize list when confirmed, otherwise None."""
        while True:
            self._print(self.MENU_TEXT)
            choice = self._input("请选择操作: ").strip()
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._delete_prize_interactive()
            elif choice == "3":
                self._reorder_interactive()
            elif choice == "4":
                self._print(self.rule_config.summary_text())
            elif choice == "5":
                if not self.rule_config.prizes:
                    self._print("请至少添加一个奖项。")
                    continue
                self._print(self.rule_config.summary_text())
                if self._confirm("确认以上规则并进入抽奖流程? (y/n): "):
                    return self.rule_config.get_prizes()
            elif choice == "0":
                return None
            else:
                self._print("无效选项，请重新输入。")

    def _confirm(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._print("请输入 y 或 n。")

    def _ask_int(self, prompt):
        while True:
            text = self._input(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            self._print("请输入正整数。")

    def _add_prize_interactive(self):
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            self._print(f"最多只能设置{MAX_PRIZES}个奖项。")
            return
        name = self._input("奖项名称: ")
        quantity = self._ask_int("奖项数量(正整数): ")
        self._print("权重规则: 1. 均匀加权  2. 积分加权  3. 工龄加权")
        weight_rule = None
        while weight_rule is None:
            choice = self._input("请选择权重规则(1/2/3): ").strip()
            weight_rule = WEIGHT_RULE_MENU.get(choice)
            if weight_rule is None:
                self._print("无效选项，请输入 1、2 或 3。")
        allow = self._confirm("是否允许重复中奖? (y/n): ")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow)
            self._print("奖项添加成功。")
        except ValueError as e:
            self._print(f"添加失败：{e}")

    def _show_prize_list(self):
        prizes = self.rule_config.prizes
        if not prizes:
            self._print("（暂无奖项）")
        for i, p in enumerate(prizes, 1):
            self._print(f"{i}. {p['name']} (数量 {p['quantity']})")

    def _delete_prize_interactive(self):
        self._show_prize_list()
        if not self.rule_config.prizes:
            return
        text = self._input("请输入要删除的奖项序号: ").strip()
        try:
            self.rule_config.remove_prize(int(text) - 1)
            self._print("删除成功。")
        except ValueError:
            self._print("奖项序号无效。")

    def _reorder_interactive(self):
        self._show_prize_list()
        if len(self.rule_config.prizes) < 2:
            self._print("奖项数量不足，无需调整顺序。")
            return
        try:
            src = int(self._input("请输入要移动的奖项序号: ").strip()) - 1
            dst = int(self._input("请输入移动到的目标位置: ").strip()) - 1
            self.rule_config.move_prize(src, dst)
            self._print("顺序调整完成。")
            self._show_prize_list()
        except ValueError:
            self._print("序号无效，顺序未调整。")
