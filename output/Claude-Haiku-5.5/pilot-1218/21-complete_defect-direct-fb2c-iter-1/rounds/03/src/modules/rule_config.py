"""Lottery rule configuration: prizes, weighting rules, order and confirmation."""


class RuleConfig:
    """Collects and validates prize configuration from the user."""

    MAX_PRIZES = 5
    WEIGHT_RULES = {
        "1": ("equal", "均匀加权（每人概率相等）"),
        "2": ("score", "积分加权（概率与参与积分成正比）"),
        "3": ("tenure", "工龄加权（概率与工龄成正比）"),
    }
    YES_ANSWERS = ("y", "yes", "是")

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------------
    # Programmatic configuration
    # ------------------------------------------------------------------
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in ("equal", "score", "tenure"):
            raise ValueError("加权规则必须为 equal / score / tenure 之一。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        return dict(prize)

    def get_prizes(self):
        """Return a copy of the configured prize list in draw order."""
        return [dict(prize) for prize in self.prizes]

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based indices, e.g. [2, 1, 3]."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("顺序无效：必须包含每个奖项序号且不重复。")
        self.prizes = [self.prizes[index - 1] for index in new_order]

    def has_duplicate_risk(self):
        """A repeated-winner risk exists when duplicates are allowed and there are several prizes."""
        return len(self.prizes) > 1 and any(prize["allow_duplicate"] for prize in self.prizes)

    def summary_text(self):
        """Build the rule summary shown before drawing."""
        lines = ["", "=== 抽奖规则摘要 ==="]
        for index, prize in enumerate(self.prizes, start=1):
            rule_label = {
                "equal": "均匀加权",
                "score": "积分加权",
                "tenure": "工龄加权",
            }[prize["weight_rule"]]
            duplicate_label = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            lines.append(
                f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"加权规则：{rule_label} | {duplicate_label}"
            )
        lines.append(f"奖项总数：{len(self.prizes)}")
        if self.has_duplicate_risk():
            lines.append("风险提示：存在重复中奖的风险，同一员工可能在多个奖项中中奖。")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Interactive configuration
    # ------------------------------------------------------------------
    def configure_interactive(self, input_func=input, print_func=print):
        """Interactively configure prizes. Returns True if the user confirms the draw."""
        print_func("\n=== 抽奖规则配置（最多 5 个奖项）===")
        while len(self.prizes) < self.MAX_PRIZES:
            print_func(f"\n-- 配置第 {len(self.prizes) + 1} 个奖项 --")
            name = self._ask_name(input_func, print_func)
            quantity = self._ask_quantity(input_func, print_func)
            weight_rule = self._ask_weight_rule(input_func, print_func)
            allow_duplicate = self._ask_yes_no(
                input_func, print_func, "是否允许该奖项的中奖者在后续奖项中重复中奖? (y/n): "
            )
            self.add_prize(name, quantity, weight_rule, allow_duplicate)
            print_func(f"奖项 '{name}' 已添加。")

            if len(self.prizes) >= self.MAX_PRIZES:
                print_func(f"已达到最大奖项数量 {self.MAX_PRIZES}。")
                break
            if not self._ask_yes_no(input_func, print_func, "是否继续添加奖项? (y/n): "):
                break

        if not self.prizes:
            print_func("未配置任何奖项，已取消抽奖。")
            return False

        if len(self.prizes) > 1 and self._ask_yes_no(
            input_func, print_func, "是否调整奖项抽取顺序? (y/n): "
        ):
            self._ask_reorder(input_func, print_func)

        print_func(self.summary_text())
        return self._ask_yes_no(input_func, print_func, "确认以上规则并开始抽奖? (y/n): ")

    def _ask_name(self, input_func, print_func):
        while True:
            name = input_func("奖项名称（需唯一）: ").strip()
            if not name:
                print_func("奖项名称不能为空，请重新输入。")
            elif any(prize["name"] == name for prize in self.prizes):
                print_func(f"奖项名称 '{name}' 已存在，请重新输入。")
            else:
                return name

    @staticmethod
    def _ask_quantity(input_func, print_func):
        while True:
            text = input_func("奖项数量（正整数）: ").strip()
            try:
                value = int(text)
            except ValueError:
                print_func("请输入正整数。")
                continue
            if value <= 0:
                print_func("数量必须大于 0。")
                continue
            return value

    def _ask_weight_rule(self, input_func, print_func):
        print_func("加权规则：")
        for key, (_, label) in self.WEIGHT_RULES.items():
            print_func(f"  {key}. {label}")
        while True:
            choice = input_func("请选择加权规则 (1/2/3): ").strip()
            if choice in self.WEIGHT_RULES:
                return self.WEIGHT_RULES[choice][0]
            print_func("无效选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, input_func, print_func, prompt):
        while True:
            answer = input_func(prompt).strip().lower()
            if answer in self.YES_ANSWERS:
                return True
            if answer in ("n", "no", "否"):
                return False
            print_func("请输入 y 或 n。")

    def _ask_reorder(self, input_func, print_func):
        print_func("当前顺序：" + ", ".join(
            f"{index}. {prize['name']}" for index, prize in enumerate(self.prizes, start=1)
        ))
        while True:
            text = input_func("请输入新的顺序（序号用空格分隔，例如 2 1 3）: ").strip()
            try:
                order = [int(part) for part in text.split()]
                self.reorder(order)
                return
            except ValueError as error:
                print_func(f"输入无效：{error}")
