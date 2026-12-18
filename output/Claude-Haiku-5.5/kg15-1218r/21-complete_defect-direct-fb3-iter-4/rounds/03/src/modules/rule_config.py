"""Lottery rule configuration: prizes, weighting, repeat-win settings."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "均匀加权（每人等概率）"),
    "2": ("score", "积分加权（概率与参与积分成正比）"),
    "3": ("tenure", "工龄加权（概率与工龄成正比）"),
}


class RuleConfig:
    """Interactive configuration of lottery prizes."""

    def __init__(self):
        self.prizes = []

    # ----------------------------------------------------------- input utils
    @staticmethod
    def _ask_positive_int(prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("请输入正整数。")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            text = input(prompt).strip().lower()
            if text in ("y", "yes", "是"):
                return True
            if text in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    # --------------------------------------------------------------- prizes
    def add_prize(self):
        """Interactively add one prize. Returns True if added."""
        if len(self.prizes) >= MAX_PRIZES:
            print(f"最多只能配置 {MAX_PRIZES} 个奖项。")
            return False

        while True:
            name = input("请输入奖项名称：").strip()
            if not name:
                print("奖项名称不能为空。")
            elif any(p["name"] == name for p in self.prizes):
                print("奖项名称已存在，请使用唯一名称。")
            else:
                break

        quantity = self._ask_positive_int("请输入奖项数量（正整数）：")

        print("请选择权重规则：")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("请输入编号 (1/2/3)：").strip()
            if choice in WEIGHT_RULE_OPTIONS:
                weight_rule = WEIGHT_RULE_OPTIONS[choice][0]
                break
            print("无效选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n)：")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"已添加奖项：{name}")
        return True

    def adjust_order(self):
        """Move a prize to a new position in the draw order."""
        if len(self.prizes) < 2:
            print("奖项数量不足，无需调整顺序。")
            return
        self.show_prizes()
        source = self._ask_positive_int("请输入要移动的奖项序号：") - 1
        target = self._ask_positive_int("请输入移动到的新序号：") - 1
        if not (0 <= source < len(self.prizes)) or not (0 <= target < len(self.prizes)):
            print("序号超出范围。")
            return
        prize = self.prizes.pop(source)
        self.prizes.insert(target, prize)
        print("奖项顺序已更新。")

    def show_prizes(self):
        if not self.prizes:
            print("尚未配置任何奖项。")
            return
        print("\n当前奖项列表（抽奖顺序）：")
        for index, prize in enumerate(self.prizes, start=1):
            label = dict((k, v) for k, v in WEIGHT_RULE_OPTIONS.values())
            rule_label = {
                "equal": "均匀加权",
                "score": "积分加权",
                "tenure": "工龄加权",
            }[prize["weight_rule"]]
            dup = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            print(f"  {index}. {prize['name']} | 数量：{prize['quantity']} | "
                  f"权重：{rule_label} | {dup}")

    def has_repeat_risk(self):
        return any(p["allow_duplicate"] for p in self.prizes)

    def show_summary(self, employee_count=None):
        self.show_prizes()
        print(f"\n奖项总数：{len(self.prizes)}")
        if employee_count is not None:
            total_quantity = sum(p["quantity"] for p in self.prizes)
            if total_quantity > employee_count:
                print(f"提示：奖项总数量（{total_quantity}）超过员工人数（{employee_count}）。")
        if self.has_repeat_risk():
            print("风险提示：存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖。")
        else:
            print("重复中奖风险：无（所有奖项均不允许重复中奖）。")

    # ------------------------------------------------------------ wizard
    def configure(self, employee_count=None):
        """Run the configuration menu.

        Returns a copy of the prize list after user confirmation, or None if
        the user cancels.
        """
        self.prizes = []
        while True:
            print("\n===== 抽奖规则配置 =====")
            print("1. 添加奖项")
            print("2. 调整奖项顺序")
            print("3. 查看规则摘要")
            print("4. 确认规则并开始抽奖")
            print("0. 取消")
            choice = input("请选择：").strip()

            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.adjust_order()
            elif choice == "3":
                self.show_summary(employee_count)
            elif choice == "4":
                if not self.prizes:
                    print("请至少添加一个奖项。")
                    continue
                self.show_summary(employee_count)
                if self._ask_yes_no("确认以上规则并开始抽奖？(y/n)："):
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                print("无效选择。")
