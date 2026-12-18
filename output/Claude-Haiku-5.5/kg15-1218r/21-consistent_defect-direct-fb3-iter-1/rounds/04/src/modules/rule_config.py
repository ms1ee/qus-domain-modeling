"""Lottery rule configuration: prizes, ordering, risk reminders, confirmation."""

MAX_PRIZES = 5
WEIGHT_RULE_MENU = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability inversely proportional to points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to months of employment)"),
}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfig:
    """Holds prize configuration and guides the user through setup."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("权重规则无效")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, from_index, to_index):
        """Move a prize from from_index to to_index (0-based)."""
        if not (0 <= from_index < len(self.prizes)) or not (0 <= to_index < len(self.prizes)):
            raise ValueError("奖项序号超出范围")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def has_repeat_risk(self, num_employees):
        """Risk of repeated winners: a duplicate-allowed prize alongside other
        prizes, or total quantity exceeding the number of employees."""
        if len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes):
            return True
        total = sum(p["quantity"] for p in self.prizes)
        return total > num_employees

    def summary(self, num_employees):
        lines = ["", "=== Rule Summary ==="]
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        for index, p in enumerate(self.prizes, 1):
            dup = "allowed" if p["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {p['name']} | Quantity: {p['quantity']} | "
                f"Weighting: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"Repeat wins: {dup}"
            )
        if self.has_repeat_risk(num_employees):
            lines.append(
                "WARNING: There is a risk of repeated winners. "
                "The same employee may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    def interactive_configure(self, num_employees):
        """Guide the user through prize setup.

        Returns a list of prize dicts after confirmation, or None if cancelled.
        """
        self.prizes = []
        print("\n=== Prize Configuration (max %d prizes) ===" % MAX_PRIZES)

        while len(self.prizes) < MAX_PRIZES:
            name = self._prompt_unique_name()
            quantity = self._prompt_positive_int("奖项数量(正整数): ")
            weight_rule = self._prompt_weight_rule()
            allow_duplicate = self._prompt_yes_no("是否允许重复中奖? (y/n): ")
            try:
                self.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as exc:
                print(f"错误: {exc}")
                continue

            if len(self.prizes) >= MAX_PRIZES:
                print("已达到最大奖项数量。")
                break
            if not self._prompt_yes_no("继续添加奖项? (y/n): "):
                break

        if not self.prizes:
            print("未配置任何奖项，已取消。")
            return None

        if self._prompt_yes_no("是否调整奖项顺序? (y/n): "):
            self._adjust_order()

        print(self.summary(num_employees))
        if not self._prompt_yes_no("确认规则并开始抽奖? (y/n): "):
            print("已取消抽奖。")
            return None
        return [dict(p) for p in self.prizes]

    def _prompt_unique_name(self):
        while True:
            name = input("奖项名称: ").strip()
            if not name:
                print("错误: 奖项名称不能为空")
            elif any(p["name"] == name for p in self.prizes):
                print("错误: 奖项名称必须唯一")
            else:
                return name

    def _prompt_positive_int(self, prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("错误: 请输入正整数")

    def _prompt_weight_rule(self):
        print("权重规则:")
        for key, (_, label) in WEIGHT_RULE_MENU.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("请选择权重规则(1/2/3): ").strip()
            if choice in WEIGHT_RULE_MENU:
                return WEIGHT_RULE_MENU[choice][0]
            print("错误: 请输入 1、2 或 3")

    @staticmethod
    def _prompt_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("错误: 请输入 y 或 n")

    def _adjust_order(self):
        while True:
            print("当前奖项顺序:")
            for index, p in enumerate(self.prizes, 1):
                print(f"  {index}. {p['name']}")
            text = input("输入 '原序号 目标序号' 移动奖项(回车结束): ").strip()
            if not text:
                return
            parts = text.split()
            try:
                if len(parts) != 2:
                    raise ValueError
                from_index, to_index = int(parts[0]) - 1, int(parts[1]) - 1
                self.move_prize(from_index, to_index)
            except ValueError:
                print("错误: 请输入两个有效序号，例如 '2 1'")
