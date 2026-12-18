"""Lottery rule configuration: prizes, ordering, summary and confirmation."""


class RuleConfigurator:
    """Interactively configures prizes for the lottery."""

    MAX_PRIZES = 5
    WEIGHT_CHOICES = {
        "1": ("equal", "统一加权（每人概率相等）"),
        "2": ("score", "积分加权（概率与参与积分成反比）"),
        "3": ("tenure", "工龄加权（概率与工龄成正比）"),
    }

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    # --------------------------------------------------------------- main flow
    def run(self):
        """Configure prizes, adjust order, show summary and ask for confirmation.

        Returns the prize list when confirmed, otherwise None.
        """
        prizes = self.configure()
        if not prizes:
            return None
        prizes = self.adjust_order(prizes)
        self._print("")
        for line in self.summary_lines(prizes):
            self._print(line)
        if self.has_repeat_risk(prizes):
            self._print("提示：存在重复中奖风险（允许重复中奖的奖项可能包含已中奖人员）。")
        if self._ask_yes_no("确认以上规则并开始抽奖？(y/n)", default=False):
            return prizes
        self._print("已取消，返回主菜单。")
        return None

    def configure(self) -> list:
        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                self._print(f"已达到最大奖项数量（{self.MAX_PRIZES}）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n)", default=False):
                break
        return prizes

    def _ask_prize(self, existing: list) -> dict:
        existing_names = {p["name"] for p in existing}
        self._print(f"\n--- 配置第 {len(existing) + 1} 个奖项 ---")
        while True:
            name = self._input("奖项名称：").strip()
            if not name:
                self._print("奖项名称不能为空。")
            elif name in existing_names:
                self._print("奖项名称必须唯一，请重新输入。")
            else:
                break
        while True:
            text = self._input("奖项数量（正整数）：").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            self._print("请输入正整数。")
        self._print("权重计算规则：")
        for key, (_, label) in self.WEIGHT_CHOICES.items():
            self._print(f"  {key}. {label}")
        while True:
            choice = self._input("请选择权重规则（1/2/3）：").strip()
            if choice in self.WEIGHT_CHOICES:
                weight_rule = self.WEIGHT_CHOICES[choice][0]
                break
            self._print("无效选择，请输入 1、2 或 3。")
        allow_duplicate = self._ask_yes_no("是否允许重复中奖（已中奖者可再次中此奖项）？(y/n)", default=False)
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def adjust_order(self, prizes: list) -> list:
        """Optionally let the user reorder prizes. Returns the final order."""
        current = list(prizes)
        if not self._ask_yes_no("是否调整奖项顺序？(y/n)", default=False):
            return current
        while True:
            self._print("当前奖项顺序：")
            for index, prize in enumerate(current, start=1):
                self._print(f"  {index}. {prize['name']}")
            text = self._input("请输入新的顺序（用逗号分隔的序号，如 2,1,3）：").strip()
            try:
                indices = [int(item.strip()) for item in text.split(",")]
            except ValueError:
                self._print("输入格式错误。")
                continue
            if sorted(indices) != list(range(1, len(current) + 1)):
                self._print("序号必须包含所有奖项且各出现一次。")
                continue
            return [current[i - 1] for i in indices]

    # ---------------------------------------------------------- summary/checks
    def summary_lines(self, prizes: list) -> list:
        lines = ["========== 抽奖规则摘要 =========="]
        for index, prize in enumerate(prizes, start=1):
            weight_label = self._weight_label(prize["weight_rule"])
            duplicate_label = "允许" if prize["allow_duplicate"] else "不允许"
            lines.append(
                f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"权重：{weight_label} | 重复中奖：{duplicate_label}"
            )
        lines.append(f"奖项总数：{len(prizes)}")
        return lines

    def has_repeat_risk(self, prizes: list) -> bool:
        """Repeat winners may occur if a later prize allows duplicates."""
        return any(prize["allow_duplicate"] for prize in prizes[1:])

    def _weight_label(self, rule: str) -> str:
        for _, (key, label) in self.WEIGHT_CHOICES.items():
            if key == rule:
                return label
        return rule

    # ----------------------------------------------------------------- helpers
    def _ask_yes_no(self, prompt: str, default: bool = False) -> bool:
        while True:
            answer = self._input(prompt).strip().lower()
            if answer == "":
                return default
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._print("请输入 y 或 n。")
