MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "均匀权重（每人机会相等）"),
    "2": ("score", "积分权重（积分越低，中奖概率越高）"),
    "3": ("tenure", "司龄权重（司龄越长，中奖概率越高）"),
}


def ask_yes_no(input_func, output, prompt):
    while True:
        answer = input_func(prompt).strip().lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        output("请输入 y 或 n。")


class RuleConfigurator:
    """Interactively configures prizes and the weighting rules."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    # ------------------------------------------------------------------ #
    # Prize construction
    # ------------------------------------------------------------------ #
    def add_prize(self, input_func=input, output=print):
        if len(self._prizes) >= MAX_PRIZES:
            output(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return False

        name = self._ask_prize_name(input_func, output)
        quantity = self._ask_quantity(input_func, output)
        weight_rule = self._ask_weight_rule(input_func, output)
        allow_duplicate = ask_yes_no(
            input_func,
            output,
            "是否允许已中奖者在本奖项再次中奖？(y/n): ",
        )
        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        output(f"已添加奖项：{name}")
        return True

    def _ask_prize_name(self, input_func, output):
        existing = {p["name"] for p in self._prizes}
        while True:
            name = input_func("请输入奖项名称（需唯一）: ").strip()
            if not name:
                output("奖项名称不能为空。")
                continue
            if name in existing:
                output(f"奖项名称“{name}”已存在，请重新输入。")
                continue
            return name

    @staticmethod
    def _ask_quantity(input_func, output):
        while True:
            text = input_func("请输入奖项数量（正整数）: ").strip()
            try:
                value = int(text)
            except ValueError:
                output("数量必须为整数。")
                continue
            if value <= 0:
                output("数量必须为正整数。")
                continue
            return value

    @staticmethod
    def _ask_weight_rule(input_func, output):
        output("请选择权重规则：")
        for key, (_, label) in WEIGHT_CHOICES.items():
            output(f"  {key}. {label}")
        while True:
            choice = input_func("请输入选项编号 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice][0]
            output("无效选项，请输入 1、2 或 3。")

    # ------------------------------------------------------------------ #
    # Ordering / risk / summary
    # ------------------------------------------------------------------ #
    def reorder(self, input_func=input, output=print):
        if len(self._prizes) < 2:
            return
        while True:
            output("当前奖项顺序：")
            for idx, prize in enumerate(self._prizes, start=1):
                output(f"  {idx}. {prize['name']}")
            text = input_func("请输入新的顺序编号（用空格分隔，如 2 1 3）: ").strip()
            try:
                order = [int(x) for x in text.split()]
            except ValueError:
                output("输入格式错误，请输入数字。")
                continue
            if sorted(order) != list(range(1, len(self._prizes) + 1)):
                output("顺序必须包含每个奖项编号且仅一次。")
                continue
            self._prizes = [self._prizes[i - 1] for i in order]
            return

    def has_repeat_risk(self):
        """A repeat winner is possible when a later prize allows previous winners."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def summary_text(self):
        lines = ["", "========== 抽奖规则摘要 =========="]
        lines.append(f"{'顺序':>4}  {'奖项名称':<12} {'数量':>6}  {'权重规则':<22} 允许重复中奖")
        labels = {rule: label for rule, label in WEIGHT_CHOICES.values()}
        for idx, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{idx:>4}  {prize['name']:<12} {prize['quantity']:>6}  "
                f"{labels[prize['weight_rule']]:<22} "
                f"{'是' if prize['allow_duplicate'] else '否'}"
            )
        lines.append(f"奖项总数: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append("警告：存在重复中奖风险，同一员工可能在多个奖项中中奖。")
        else:
            lines.append("重复中奖风险: 无")
        lines.append("==================================")
        return "\n".join(lines)

    def to_engine_prizes(self):
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self._prizes
        ]

    # ------------------------------------------------------------------ #
    # Full configuration flow
    # ------------------------------------------------------------------ #
    def configure(self, input_func=input, output=print):
        """Run the configuration flow. Returns engine-ready prizes or None if cancelled."""
        self._prizes = []
        while len(self._prizes) < MAX_PRIZES:
            self.add_prize(input_func, output)
            if len(self._prizes) >= MAX_PRIZES:
                break
            if not ask_yes_no(input_func, output, "是否继续添加奖项？(y/n): "):
                break

        if not self._prizes:
            output("至少需要配置一个奖项。")
            return None

        if len(self._prizes) > 1 and ask_yes_no(
            input_func, output, "是否调整奖项抽取顺序？(y/n): "
        ):
            self.reorder(input_func, output)

        output(self.summary_text())
        if ask_yes_no(input_func, output, "确认以上规则并开始抽奖？(y/n): "):
            return self.to_engine_prizes()
        return None
