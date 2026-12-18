"""Lottery rule configuration: prizes, weight rules, summary and confirmation."""

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_NAMES = {
    "equal": "统一权重（每人概率相等）",
    "score": "积分权重（按参与积分比例）",
    "tenure": "工龄权重（按入职月数比例）",
}
MAX_PRIZES = 5


class RuleConfigurator:
    """Interactive configuration of lottery prizes."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    # ----- Main flow -----
    def configure(self, employee_count):
        """Run the configuration loop. Returns the confirmed prize list, or None if cancelled."""
        self.prizes = []
        while True:
            self._show_prizes()
            choice = self._ask("请选择操作：1-添加奖项 2-调整奖项顺序 3-删除奖项 4-完成配置 0-取消 : ")
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.move_prize()
            elif choice == "3":
                self.delete_prize()
            elif choice == "4":
                if not self.prizes:
                    self._print("请至少添加一个奖项。")
                    continue
                self._print(self.build_summary(employee_count))
                if self._confirm("确认以上规则并进入抽奖流程？(y/n): "):
                    return [dict(prize) for prize in self.prizes]
            elif choice == "0":
                self._print("已取消抽奖配置。")
                return None
            else:
                self._print("无效选项，请重新输入。")

    # ----- Prize editing -----
    def add_prize(self):
        """Add a prize after collecting its settings."""
        if len(self.prizes) >= MAX_PRIZES:
            self._print("最多只能添加 {} 个奖项。".format(MAX_PRIZES))
            return
        name = self._ask("请输入奖项名称：")
        if not name:
            self._print("奖项名称不能为空。")
            return
        if any(prize["name"] == name for prize in self.prizes):
            self._print("奖项名称已存在，必须唯一。")
            return
        quantity = self._ask_positive_int("请输入奖项数量（正整数）：")
        if quantity is None:
            return
        self._print("请选择权重规则：1-统一权重 2-积分权重 3-工龄权重")
        rule_choice = self._ask("输入编号 (1/2/3)：")
        if rule_choice not in WEIGHT_RULE_CHOICES:
            self._print("无效的权重规则。")
            return
        allow_duplicate = self._confirm("是否允许重复中奖？(y/n，选 n 则中奖者不再参与后续奖项)：")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": WEIGHT_RULE_CHOICES[rule_choice],
            "allow_duplicate": allow_duplicate,
        })
        self._print("奖项已添加。")

    def move_prize(self):
        """Move a prize from one position to another (1-based)."""
        if len(self.prizes) < 2:
            self._print("奖项数量不足，无需调整顺序。")
            return
        source = self._ask_index("请输入要移动的奖项序号：")
        if source is None:
            return
        target = self._ask_index("请输入移动到的目标序号：")
        if target is None:
            return
        prize = self.prizes.pop(source)
        self.prizes.insert(target, prize)
        self._print("奖项顺序已调整。")

    def delete_prize(self):
        """Delete a prize by its 1-based index."""
        if not self.prizes:
            self._print("当前没有奖项。")
            return
        index = self._ask_index("请输入要删除的奖项序号：")
        if index is None:
            return
        removed = self.prizes.pop(index)
        self._print("已删除奖项：{}".format(removed["name"]))

    # ----- Summary -----
    def build_summary(self, employee_count):
        """Build the rule summary text."""
        lines = ["========== 抽奖规则摘要 =========="]
        total_items = 0
        for index, prize in enumerate(self.prizes, start=1):
            total_items += prize["quantity"]
            lines.append("{}. {} | 数量：{} | 权重：{} | 允许重复中奖：{}".format(
                index, prize["name"], prize["quantity"],
                WEIGHT_RULE_NAMES[prize["weight_rule"]],
                "是" if prize["allow_duplicate"] else "否"))
        lines.append("奖项总数：{}".format(len(self.prizes)))
        lines.append("中奖名额总数：{}".format(total_items))
        if total_items > employee_count:
            lines.append("警告：中奖名额总数超过员工人数，部分奖项可能无法完成抽取。")
        if len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes):
            lines.append("警告：存在重复中奖风险——允许重复中奖的奖项中的中奖者可能再次中奖。")
        return "\n".join(lines)

    # ----- Helpers -----
    def _show_prizes(self):
        self._print("当前奖项列表：")
        if not self.prizes:
            self._print("  （暂无奖项）")
        for index, prize in enumerate(self.prizes, start=1):
            self._print("  {}. {}  数量={}  权重={}  允许重复={}".format(
                index, prize["name"], prize["quantity"], prize["weight_rule"],
                "是" if prize["allow_duplicate"] else "否"))

    def _ask(self, prompt):
        return self._input(prompt).strip()

    def _ask_positive_int(self, prompt):
        text = self._ask(prompt)
        try:
            value = int(text)
        except ValueError:
            self._print("数量必须为正整数。")
            return None
        if value <= 0:
            self._print("数量必须为正整数。")
            return None
        return value

    def _ask_index(self, prompt):
        text = self._ask(prompt)
        try:
            number = int(text)
        except ValueError:
            self._print("序号必须为整数。")
            return None
        if number < 1 or number > len(self.prizes):
            self._print("序号超出范围。")
            return None
        return number - 1

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes", "是")
