"""Lottery rule configuration: prizes, weighting rules and confirmation."""


class RuleConfigurator:
    """Interactively configures prizes for the lottery."""

    MAX_PRIZES = 5
    WEIGHT_CHOICES = {
        "1": ("equal", "统一加权（每位员工中奖概率相等）"),
        "2": ("score", "积分加权（与参与积分成反比，积分越低概率越高）"),
        "3": ("tenure", "工龄加权（与工龄成正比，工龄越长概率越高；权重 = 个体工龄 / 总工龄）"),
    }
    WEIGHT_NAMES = {
        "equal": "统一加权",
        "score": "积分加权",
        "tenure": "工龄加权",
    }

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------ main flow
    def configure(self):
        """Run the configuration flow.

        Returns a list of prize dicts (keys: name, quantity, weight_rule,
        allow_duplicate) once confirmed, or None if cancelled.
        """
        self.prizes = []
        self._print_weight_explanation()

        while len(self.prizes) < self.MAX_PRIZES:
            self._add_prize()
            if len(self.prizes) >= self.MAX_PRIZES:
                print(f"已达到最大奖项数量（{self.MAX_PRIZES}）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        if not self.prizes:
            print("未添加任何奖项。")
            return None

        if self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            self._adjust_order()

        self._show_summary()

        if not self._ask_yes_no("确认以上规则并开始抽奖？(y/n): "):
            return None
        return [dict(prize) for prize in self.prizes]

    # ------------------------------------------------------------- helpers
    def _print_weight_explanation(self):
        print("\n---- 加权规则说明 ----")
        print("统一加权：每位员工中奖概率相等。")
        print("积分加权：概率与参与积分成反比，积分越低中奖概率越高。")
        print("工龄加权：概率与工龄成正比，个体权重 = 个体工龄 / 总工龄。")
        print("----------------------\n")

    def _add_prize(self):
        print(f"\n--- 添加第 {len(self.prizes) + 1} 个奖项 ---")
        name = self._ask_prize_name()
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no(
            "是否允许该奖项的中奖者与之前奖项的中奖者重复？(y/n): "
        )
        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        print(f"已添加奖项：{name}")

    def _ask_prize_name(self):
        existing = {prize["name"] for prize in self.prizes}
        while True:
            name = input("请输入奖项名称: ").strip()
            if not name:
                print("奖项名称不能为空，请重新输入。")
            elif name in existing:
                print("奖项名称必须唯一，该名称已存在，请重新输入。")
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = input("请输入奖项数量（正整数）: ").strip()
            try:
                value = int(text)
            except ValueError:
                print("请输入有效的整数。")
                continue
            if value <= 0:
                print("奖项数量必须为正整数。")
                continue
            return value

    def _ask_weight_rule(self):
        print("请选择加权规则：")
        for key, (_, description) in self.WEIGHT_CHOICES.items():
            print(f"  {key}. {description}")
        while True:
            choice = input("请输入序号 (1/2/3): ").strip()
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice][0]
            print("无效的选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _adjust_order(self):
        count = len(self.prizes)
        while True:
            print("当前抽取顺序：")
            self._print_prize_list()
            text = input(f"请输入新的顺序（用逗号分隔的序号，如 {','.join(str(i) for i in range(1, count + 1))}）: ").strip()
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("格式错误，请输入逗号分隔的序号。")
                continue
            if sorted(order) != list(range(1, count + 1)):
                print(f"序号必须包含 1 到 {count} 的每个数字且不重复。")
                continue
            self.prizes = [self.prizes[i - 1] for i in order]
            print("奖项顺序已调整。")
            return

    def _print_prize_list(self):
        for index, prize in enumerate(self.prizes, start=1):
            print(
                f"  {index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"加权: {self.WEIGHT_NAMES[prize['weight_rule']]} | "
                f"允许重复中奖: {'是' if prize['allow_duplicate'] else '否'}"
            )

    def _show_summary(self):
        print("\n==== 抽奖规则摘要 ====")
        self._print_prize_list()
        total_quantity = sum(prize["quantity"] for prize in self.prizes)
        print(f"奖项总数：{len(self.prizes)}")
        print(f"计划中奖总人次：{total_quantity}")

        repeat_prizes = [p["name"] for p in self.prizes if p["allow_duplicate"]]
        if repeat_prizes:
            print(
                "【风险提示】存在重复中奖风险：以下奖项允许重复中奖 -> "
                + "、".join(repeat_prizes)
            )
        else:
            print("未检测到重复中奖风险。")
        print("======================\n")
