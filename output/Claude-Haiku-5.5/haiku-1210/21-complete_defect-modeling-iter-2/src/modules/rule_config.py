"""Interactive lottery rule configuration."""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "统一加权（uniform）",
    "score": "积分加权（points）",
    "tenure": "工龄加权（tenure）",
}


class RuleConfigurator:
    """Collects prize configuration from the user."""

    MAX_PRIZES = 5

    def __init__(self, input_func=None, output_func=None):
        self._input = input_func or input
        self._output = output_func or print
        self.prizes = []

    def configure(self):
        """Run the interactive configuration.

        Returns a list of prize dicts (keys: name, quantity, weight_rule,
        allow_duplicate) once the user confirms, or None if cancelled.
        """
        self.prizes = []
        self._output("\n=== 抽奖规则配置 ===")
        while True:
            self._output(self.summary())
            choice = self._input(
                "请选择：1-添加奖项  2-调整奖项顺序  3-确认并开始抽奖  0-取消：").strip()
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._adjust_order_interactive()
            elif choice == "3":
                if not self.prizes:
                    self._output("请至少添加一个奖项。")
                    continue
                if self._confirm("确认以上规则并开始抽奖？(y/n)："):
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                self._output("无效选项，请重新输入。")

    def has_repeat_winner_risk(self):
        """True when any prize allows repeated winners."""
        return any(p["allow_duplicate"] for p in self.prizes)

    def summary(self):
        lines = ["", "--- 抽奖规则摘要 ---", f"奖项总数：{len(self.prizes)}"]
        if not self.prizes:
            lines.append("（暂无奖项）")
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | 人数：{prize['quantity']} | "
                f"权重规则：{WEIGHT_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        if self.has_repeat_winner_risk():
            lines.append("提示：存在重复中奖风险，部分奖项允许重复中奖，同一员工可能多次中奖。")
        return "\n".join(lines)

    # ----- internal helpers ---------------------------------------------------

    def _add_prize_interactive(self):
        if len(self.prizes) >= self.MAX_PRIZES:
            self._output(f"最多只能添加 {self.MAX_PRIZES} 个奖项。")
            return
        name = self._ask_unique_name()
        quantity = self._ask_positive_int("请输入中奖人数（正整数）：")
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._confirm("是否允许重复中奖？(y/n)：")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        self._output(f"已添加奖项：{name}")

    def _adjust_order_interactive(self):
        if len(self.prizes) < 2:
            self._output("奖项数量不足两个，无需调整顺序。")
            return
        source = self._ask_index("请输入要移动的奖项序号：", len(self.prizes))
        target = self._ask_index("请输入移动到的目标序号：", len(self.prizes))
        prize = self.prizes.pop(source - 1)
        self.prizes.insert(target - 1, prize)
        self._output("奖项顺序已更新。")

    def _ask_unique_name(self):
        existing = {p["name"] for p in self.prizes}
        while True:
            name = self._input("请输入奖项名称（不可重复）：").strip()
            if not name:
                self._output("奖项名称不能为空。")
            elif name in existing:
                self._output(f"奖项名称 '{name}' 已存在，请重新输入。")
            else:
                return name

    def _ask_positive_int(self, prompt):
        while True:
            text = self._input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                value = 0
            if value > 0:
                return value
            self._output("请输入大于 0 的整数。")

    def _ask_index(self, prompt, size):
        while True:
            text = self._input(prompt).strip()
            if text.isdigit() and 1 <= int(text) <= size:
                return int(text)
            self._output(f"请输入 1 到 {size} 之间的序号。")

    def _ask_weight_rule(self):
        self._output("权重规则：1-统一加权  2-积分加权  3-工龄加权")
        self._output("说明：统一加权每人概率相等；积分加权概率正比于参与积分；"
                     "工龄加权概率正比于工龄。个人权重 = 个人指标值 / 总指标值。")
        while True:
            choice = self._input("请选择权重规则（1/2/3）：").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice]
            self._output("无效选项，请输入 1、2 或 3。")

    def _confirm(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._output("请输入 y 或 n。")
