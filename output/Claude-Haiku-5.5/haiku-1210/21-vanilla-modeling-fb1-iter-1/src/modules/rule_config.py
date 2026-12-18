"""Lottery rule configuration: prizes, weight rules, order adjustment and confirmation."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "统一加权（每人概率相同）"),
    "2": ("score", "积分加权（概率正比于参与积分）"),
    "3": ("tenure", "工龄加权（概率正比于在职月数）"),
}

WEIGHT_LABELS = {
    "equal": "统一加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class LotteryRuleConfigurator:
    """Interactively configures prizes and confirms the lottery rules."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self, employee_count):
        """
        Configure prizes interactively.
        Returns the confirmed list of prize dicts, or None if the user cancels.
        """
        self._output("\n=== 抽奖规则配置 ===")
        self._output(f"员工总人数：{employee_count}，最多可配置 {MAX_PRIZES} 个奖项。")

        prizes = []
        while len(prizes) < MAX_PRIZES:
            self._output(f"\n--- 配置第 {len(prizes) + 1} 个奖项 ---")
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= MAX_PRIZES:
                self._output(f"已达到最大奖项数量（{MAX_PRIZES}个）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        prizes = self.adjust_order(prizes)

        self.print_summary(prizes)
        if not self._ask_yes_no("确认以上规则并开始抽奖？(y/n): "):
            self._output("已取消抽奖。")
            return None
        return prizes

    def _ask_prize(self, existing):
        name = self._ask_name(existing)
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_name(self, existing):
        existing_names = {p["name"] for p in existing}
        while True:
            name = self._input("奖项名称（需唯一）: ").strip()
            if not name:
                self._output("奖项名称不能为空，请重新输入。")
            elif name in existing_names:
                self._output(f"奖项名称“{name}”已存在，请使用其他名称。")
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = self._input("奖项数量（正整数）: ").strip()
            try:
                value = int(text)
            except ValueError:
                self._output("数量必须为正整数，请重新输入。")
                continue
            if value <= 0:
                self._output("数量必须为正整数，请重新输入。")
                continue
            return value

    def _ask_weight_rule(self):
        self._output("权重规则：")
        for key, (_, label) in WEIGHT_CHOICES.items():
            self._output(f"  {key}. {label}")
        while True:
            choice = self._input("请选择权重规则 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice][0]
            self._output("无效选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._output("请输入 y 或 n。")

    def adjust_order(self, prizes):
        """Allow the user to change the drawing order of prizes."""
        prizes = list(prizes)
        while len(prizes) > 1:
            self._output("\n当前抽奖顺序：")
            for idx, prize in enumerate(prizes, 1):
                self._output(f"  {idx}. {prize['name']}")
            text = self._input("调整顺序请输入“原位置 新位置”（如 2 1），直接回车跳过: ").strip()
            if not text:
                break
            parts = text.replace(",", " ").split()
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                self._output("输入格式错误，请输入两个位置编号，如 2 1。")
                continue
            src, dst = int(parts[0]), int(parts[1])
            if not (1 <= src <= len(prizes) and 1 <= dst <= len(prizes)):
                self._output("位置编号超出范围。")
                continue
            prize = prizes.pop(src - 1)
            prizes.insert(dst - 1, prize)
        return prizes

    @staticmethod
    def has_repeat_risk(prizes):
        """True if any prize allows repeated wins, which may cause the same person to win again."""
        return any(p["allow_duplicate"] for p in prizes)

    def print_summary(self, prizes):
        self._output("\n=== 抽奖规则摘要 ===")
        for idx, prize in enumerate(prizes, 1):
            repeat_text = "允许" if prize["allow_duplicate"] else "不允许"
            self._output(
                f"  {idx}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{WEIGHT_LABELS.get(prize['weight_rule'], prize['weight_rule'])} | "
                f"重复中奖：{repeat_text}"
            )
        self._output(f"奖项总数：{len(prizes)}")
        if self.has_repeat_risk(prizes):
            self._output("提醒：存在重复中奖风险，部分奖项允许同一员工多次中奖。")
        else:
            self._output("未发现重复中奖风险。")
