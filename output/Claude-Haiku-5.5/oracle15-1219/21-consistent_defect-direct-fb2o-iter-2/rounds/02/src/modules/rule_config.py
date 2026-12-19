"""Lottery rule configuration: prizes, weight rules, duplicate settings and confirmation."""


class RuleConfigurator:
    """Interactive configuration of up to 5 prizes."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "统一权重（每人中奖概率相等）"),
        "2": ("score", "积分权重（积分越高，概率越低，与积分成反比）"),
        "3": ("tenure", "工龄权重（在职月数越长，概率越高，与工龄成正比）"),
    }

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self.prizes = []

    def configure(self):
        """
        Run the configuration flow.
        Returns the list of prize dicts once the user confirms, or None if cancelled.
        """
        self.prizes = []
        self._print("\n=== 抽奖规则配置（最多5个奖项）===")
        while len(self.prizes) < self.MAX_PRIZES:
            self.prizes.append(self._ask_prize(len(self.prizes) + 1))
            if len(self.prizes) >= self.MAX_PRIZES:
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        while True:
            self._show_summary()
            choice = self._input("请选择 [c]确认并开始抽奖 [r]调整奖项顺序 [x]取消 > ").strip().lower()
            if choice == "c":
                return [dict(p) for p in self.prizes]
            if choice == "r":
                self._reorder()
            elif choice == "x":
                self._print("已取消抽奖配置。")
                return None
            else:
                self._print("无效选项，请重新输入。")

    def _ask_prize(self, index):
        self._print(f"\n--- 配置第 {index} 个奖项 ---")
        name = self._ask_prize_name()
        quantity = self._ask_quantity()
        rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_prize_name(self):
        existing = {p["name"] for p in self.prizes}
        while True:
            name = self._input("奖项名称（需唯一）: ").strip()
            if not name:
                self._print("奖项名称不能为空。")
            elif name in existing:
                self._print("奖项名称已存在，请使用其他名称。")
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = self._input("中奖人数（正整数）: ").strip()
            if text.isdigit() and int(text) > 0:
                return int(text)
            self._print("请输入大于0的整数。")

    def _ask_weight_rule(self):
        self._print("权重规则：")
        for key, (_, label) in self.WEIGHT_OPTIONS.items():
            self._print(f"  {key}. {label}")
        while True:
            choice = self._input("请选择权重规则 (1/2/3): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                return self.WEIGHT_OPTIONS[choice][0]
            self._print("无效选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._print("请输入 y 或 n。")

    def _label_of(self, rule):
        for _, (key, label) in self.WEIGHT_OPTIONS.items():
            if key == rule:
                return label
        return rule

    def _show_summary(self):
        self._print("\n=== 规则摘要 ===")
        for index, prize in enumerate(self.prizes, start=1):
            self._print(
                f"{index}. {prize['name']} | 人数: {prize['quantity']} | "
                f"权重: {self._label_of(prize['weight_rule'])} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )
        self._print(f"奖项总数: {len(self.prizes)}")
        if any(p["allow_duplicate"] for p in self.prizes):
            self._print("⚠ 风险提示：存在允许重复中奖的奖项，同一员工可能在多个奖项中重复中奖。")

    def _reorder(self):
        count = len(self.prizes)
        while True:
            text = self._input(f"请输入新的奖项顺序（1-{count}的编号，用逗号分隔，如 2,1）: ").strip()
            try:
                order = [int(x.strip()) for x in text.split(",")]
            except ValueError:
                self._print("格式错误，请输入编号并用逗号分隔。")
                continue
            if sorted(order) != list(range(1, count + 1)):
                self._print("顺序无效，每个奖项编号必须恰好出现一次。")
                continue
            self.prizes = [self.prizes[i - 1] for i in order]
            self._print("奖项顺序已调整。")
            return
