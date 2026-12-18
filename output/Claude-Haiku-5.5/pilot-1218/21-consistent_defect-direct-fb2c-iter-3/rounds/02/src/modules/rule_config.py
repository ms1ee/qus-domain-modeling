"""Interactive lottery rule configuration."""


class RuleConfigurator:
    """Collects prize configuration from the user."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {
        "1": ("equal", "均匀加权（每位员工中奖概率相等）"),
        "2": ("score", "积分加权（参与积分越低，中奖概率越高，权重 = 1/(积分+1) 归一化）"),
        "3": ("tenure", "工龄加权（工龄越长，中奖概率越高，权重 = 个人工龄 / 总工龄）"),
    }
    RULE_LABELS = {"equal": "均匀加权", "score": "积分加权", "tenure": "工龄加权"}

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self):
        """Run the configuration dialogue. Returns prize list or None if cancelled."""
        self._print_intro()
        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                self._output(f"已达到最大奖项数量（{self.MAX_PRIZES}）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        if len(prizes) > 1 and self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            prizes = self._reorder(prizes)

        self.show_summary(prizes)
        if self._ask_yes_no("确认以上规则并开始抽奖？(y/n): "):
            return prizes
        self._output("已取消抽奖。")
        return None

    def show_summary(self, prizes: list) -> None:
        self._output("==== 抽奖规则摘要 ====")
        for index, prize in enumerate(prizes, start=1):
            self._output(
                f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"加权规则：{self.RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        self._output(f"奖项总数：{len(prizes)}")
        if any(prize["allow_duplicate"] for prize in prizes):
            self._output(
                "风险提示：存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖。"
            )

    def _print_intro(self) -> None:
        self._output("==== 抽奖规则配置 ====")
        self._output(f"最多可添加 {self.MAX_PRIZES} 个奖项。加权规则说明：")
        for key, (_, description) in self.RULE_OPTIONS.items():
            self._output(f"  {key}. {description}")

    def _ask_prize(self, existing: list) -> dict:
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = self._input("请输入奖项名称: ").strip()
            if not name:
                self._output("奖项名称不能为空，请重新输入。")
            elif name in existing_names:
                self._output("奖项名称必须唯一，请重新输入。")
            else:
                break
        quantity = self._ask_positive_int("请输入奖项数量（正整数）: ")
        rule = self._ask_rule()
        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = self._input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                self._output("请输入正整数。")
                continue
            if value <= 0:
                self._output("请输入正整数。")
                continue
            return value

    def _ask_rule(self) -> str:
        while True:
            self._output("请选择加权规则：")
            for key, (_, description) in self.RULE_OPTIONS.items():
                self._output(f"  {key}. {description}")
            choice = self._input("输入编号（1/2/3）: ").strip()
            if choice in self.RULE_OPTIONS:
                return self.RULE_OPTIONS[choice][0]
            self._output("无效的选项，请重新选择。")

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._output("请输入 y 或 n。")

    def _reorder(self, prizes: list) -> list:
        prizes = list(prizes)
        while True:
            self._output("当前奖项顺序：")
            for index, prize in enumerate(prizes, start=1):
                self._output(f"  {index}. {prize['name']}")
            text = self._input("输入“原序号 新序号”调整顺序，直接回车完成: ").strip()
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(p.isdigit() for p in parts):
                self._output("格式错误，请输入两个序号，例如：3 1")
                continue
            source, target = int(parts[0]) - 1, int(parts[1]) - 1
            if not (0 <= source < len(prizes) and 0 <= target < len(prizes)):
                self._output("序号超出范围。")
                continue
            prize = prizes.pop(source)
            prizes.insert(target, prize)
        return prizes
