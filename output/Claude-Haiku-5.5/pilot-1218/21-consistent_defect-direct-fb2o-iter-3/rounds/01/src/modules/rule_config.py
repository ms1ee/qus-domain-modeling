"""Lottery rule configuration: prizes, weighting rules, order and confirmation."""

MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "均匀加权 (每人概率相等)"),
    "2": ("score", "积分加权 (概率与参与积分成反比)"),
    "3": ("tenure", "工龄加权 (概率与入职月数成正比)"),
}


class RuleConfigurator:
    """Interactively configures prizes for the lottery."""

    def __init__(self):
        self.prizes = []

    def configure(self, employee_count: int):
        """Run the configuration menu. Returns the confirmed prize list, or None to cancel."""
        self.prizes = []
        while True:
            print("\n===== 抽奖规则配置 =====")
            print("1. 添加奖项")
            print("2. 调整奖项顺序")
            print("3. 完成配置并查看规则摘要")
            print("0. 返回主菜单")
            choice = input("请选择: ").strip()

            if choice == "1":
                self._add_prize(employee_count)
            elif choice == "2":
                self._reorder()
            elif choice == "3":
                if not self.prizes:
                    print("请至少添加一个奖项。")
                    continue
                self._print_summary(employee_count)
                if self._ask_yes_no("确认并开始抽奖? (y/n): "):
                    return list(self.prizes)
                print("已取消确认，可继续修改规则。")
            elif choice == "0":
                return None
            else:
                print("无效选择，请重新输入。")

    def _add_prize(self, employee_count: int) -> None:
        if len(self.prizes) >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return

        name = self._ask_non_empty("奖项名称: ")
        if any(p["name"] == name for p in self.prizes):
            print("奖项名称必须唯一，该名称已存在。")
            return

        quantity = self._ask_positive_int("中奖人数 (正整数): ")

        print("权重计算规则:")
        for key, (_, label) in WEIGHT_OPTIONS.items():
            print(f"  {key}. {label}")
        weight_rule = None
        while weight_rule is None:
            opt = input("请选择权重规则 (1/2/3): ").strip()
            if opt in WEIGHT_OPTIONS:
                weight_rule = WEIGHT_OPTIONS[opt][0]
            else:
                print("无效选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖? (y/n): ")

        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        print(f"已添加奖项: {name}")

    def _reorder(self) -> None:
        if len(self.prizes) < 2:
            print("奖项数量不足，无需调整顺序。")
            return
        self._show_prizes()
        raw = input("请输入新的顺序 (用空格分隔的序号，如 2 1 3): ").strip()
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("输入格式错误。")
            return
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            print("序号必须包含全部奖项且不重复。")
            return
        self.prizes = [self.prizes[i - 1] for i in order]
        print("奖项顺序已更新。")

    def _show_prizes(self) -> None:
        for i, p in enumerate(self.prizes, 1):
            print(f"  {i}. {p['name']} | 人数 {p['quantity']} | "
                  f"权重 {self._label(p['weight_rule'])} | "
                  f"允许重复中奖: {'是' if p['allow_duplicate'] else '否'}")

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when multiple prizes exist and any allows duplicates."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def _print_summary(self, employee_count: int) -> None:
        print("\n===== 规则摘要 =====")
        self._show_prizes()
        print(f"奖项总数: {len(self.prizes)}")
        total_quantity = sum(p["quantity"] for p in self.prizes)
        print(f"计划中奖总人数: {total_quantity} (员工总数: {employee_count})")
        if self.has_repeat_risk():
            print("警告: 存在重复中奖风险——部分奖项允许同一员工多次中奖。")
        else:
            print("重复中奖风险: 无")

    @staticmethod
    def _label(rule: str) -> str:
        for _, (key, label) in WEIGHT_OPTIONS.items():
            if key == rule:
                return label
        return rule

    @staticmethod
    def _ask_non_empty(prompt: str) -> str:
        while True:
            value = input(prompt).strip()
            if value:
                return value
            print("输入不能为空。")

    @staticmethod
    def _ask_positive_int(prompt: str) -> int:
        while True:
            value = input(prompt).strip()
            try:
                number = int(value)
                if number > 0:
                    return number
            except ValueError:
                pass
            print("请输入正整数。")

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            value = input(prompt).strip().lower()
            if value in ("y", "yes", "是"):
                return True
            if value in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")
