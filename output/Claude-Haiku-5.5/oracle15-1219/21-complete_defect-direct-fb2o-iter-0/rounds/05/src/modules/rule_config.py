"""Lottery rule configuration: prizes, weight rules, risk checks and interactive setup."""


class RuleConfigurator:
    """Configures prizes for the lottery."""

    MAX_PRIZES = 5
    WEIGHT_CHOICES = {
        "1": ("equal", "均匀加权（每人概率相等）"),
        "2": ("score", "积分加权（概率与参与积分成正比）"),
        "3": ("tenure", "工龄加权（概率与工龄成正比）"),
    }
    WEIGHT_NAMES = {
        "equal": "均匀加权",
        "score": "积分加权",
        "tenure": "工龄加权",
    }

    def __init__(self):
        self.prizes = []

    # ---------------------------------------------------------- programmatic
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating its configuration. Raises ValueError on invalid input."""
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("奖项名称不能为空。")
        name = name.strip()
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 “{name}” 已存在，名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in self.WEIGHT_NAMES:
            raise ValueError("权重规则必须为 equal / score / tenure 之一。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return prize

    def reorder(self, order):
        """Reorder prizes. `order` is a list of 1-based positions, e.g. [2, 1, 3]."""
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("顺序必须包含每个奖项的序号且不能重复。")
        self.prizes = [self.prizes[i - 1] for i in order]

    def get_prizes(self):
        """Return a copy of the configured prizes in draw order."""
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self):
        """Repeated winners are possible if more than one prize exists and any allows duplicates."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def summary_text(self, employee_count=None):
        """Return the rule summary shown before the draw starts."""
        lines = ["=== 抽奖规则摘要 ==="]
        if not self.prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)
        for i, p in enumerate(self.prizes, 1):
            dup = "允许" if p["allow_duplicate"] else "不允许"
            lines.append(
                f"{i}. {p['name']} | 数量：{p['quantity']} | "
                f"权重：{self.WEIGHT_NAMES[p['weight_rule']]} | 重复中奖：{dup}"
            )
        total_quantity = sum(p["quantity"] for p in self.prizes)
        lines.append(f"奖项总数：{len(self.prizes)}")
        lines.append(f"奖品总数量：{total_quantity}")
        if employee_count is not None and total_quantity > employee_count:
            lines.append(f"警告：奖品总数量（{total_quantity}）超过员工人数（{employee_count}）。")
        if self.has_repeat_risk():
            lines.append("风险提示：存在重复中奖的可能，同一员工可能在多个奖项中中奖。")
        return "\n".join(lines)

    # ------------------------------------------------------------ interactive
    def interactive_configure(self, employee_count=None):
        """Interactively configure prizes. Returns True if the user confirms the draw."""
        self.prizes = []
        print("=== 抽奖规则配置 ===")
        while len(self.prizes) < self.MAX_PRIZES:
            print(f"\n配置第 {len(self.prizes) + 1} 个奖项（最多 {self.MAX_PRIZES} 个）")
            name = self._ask_name()
            quantity = self._ask_quantity()
            weight_rule = self._ask_weight_rule()
            allow_dup = self._ask_yes_no("是否允许重复中奖？(y/n): ")
            try:
                self.add_prize(name, quantity, weight_rule, allow_dup)
            except ValueError as exc:
                print(f"配置失败：{exc}")
                continue
            print("奖项已添加。")
            if len(self.prizes) >= self.MAX_PRIZES:
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        if not self.prizes:
            print("未配置任何奖项，已取消。")
            return False

        if len(self.prizes) > 1 and self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            self._ask_reorder()

        print()
        print(self.summary_text(employee_count))
        return self._ask_yes_no("确认规则并开始抽奖？(y/n): ")

    def _ask_name(self):
        existing = {p["name"] for p in self.prizes}
        while True:
            name = input("奖项名称：").strip()
            if not name:
                print("奖项名称不能为空。")
            elif name in existing:
                print("奖项名称必须唯一，该名称已存在。")
            else:
                return name

    def _ask_quantity(self):
        while True:
            text = input("奖项数量（正整数）：").strip()
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数。")
                continue
            if value <= 0:
                print("数量必须大于 0。")
                continue
            return value

    def _ask_weight_rule(self):
        print("权重规则：")
        for key, (_, desc) in self.WEIGHT_CHOICES.items():
            print(f"  {key}. {desc}")
        while True:
            choice = input("请选择权重规则（1/2/3）：").strip()
            if choice in self.WEIGHT_CHOICES:
                return self.WEIGHT_CHOICES[choice][0]
            print("无效选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _ask_reorder(self):
        print("当前顺序：")
        for i, p in enumerate(self.prizes, 1):
            print(f"  {i}. {p['name']}")
        while True:
            text = input("请输入新的顺序（用空格分隔，如 2 1 3）：").strip()
            try:
                order = [int(x) for x in text.split()]
                self.reorder(order)
                print("顺序已调整。")
                return
            except ValueError as exc:
                print(f"输入无效：{exc}")
