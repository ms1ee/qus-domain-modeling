"""Lottery rule configuration: prizes, weight rules, summary and ordering."""

MAX_PRIZES = 5
VALID_RULES = ("equal", "score", "tenure")
RULE_LABELS = {
    "equal": "统一权重（每人概率相等）",
    "score": "积分权重（概率与参与积分成反比）",
    "tenure": "工龄权重（概率与工龄成正比）",
}
RULE_MENU = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class RuleConfigurator:
    """Holds and validates the prize configuration."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Validate and add a prize. Raises ValueError with a Chinese message on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError("奖项名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能设置 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖品数量必须为正整数。")
        if weight_rule not in VALID_RULES:
            raise ValueError("权重规则无效。")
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

    def reorder(self, new_order):
        """Reorder prizes; new_order is a list of zero-based indices."""
        if sorted(new_order) != list(range(len(self.prizes))):
            raise ValueError("奖项顺序无效，请输入每个奖项序号且不重复。")
        self.prizes = [self.prizes[i] for i in new_order]
        return list(self.prizes)

    def has_duplicate_risk(self):
        """Repeated winners are possible when more than one prize exists and duplicates are allowed."""
        return len(self.prizes) > 1 and any(p["allow_duplicate"] for p in self.prizes)

    def build_summary(self):
        """Return the rule summary text."""
        lines = ["\n========== 抽奖规则摘要 =========="]
        lines.append(f"奖项总数: {len(self.prizes)}")
        for index, prize in enumerate(self.prizes, start=1):
            dup = "是" if prize["allow_duplicate"] else "否"
            lines.append(
                f"{index}. {prize['name']} | 数量: {prize['quantity']} | "
                f"权重: {RULE_LABELS[prize['weight_rule']]} | 允许重复中奖: {dup}"
            )
        if self.has_duplicate_risk():
            lines.append("警告：存在重复中奖风险，部分奖项允许已中奖人员再次中奖。")
        else:
            lines.append("重复中奖风险：无。")
        return "\n".join(lines)

    def interactive_configure(self):
        """Interactively configure up to MAX_PRIZES prizes. Returns the prize list."""
        self.prizes = []
        while len(self.prizes) < MAX_PRIZES:
            print(f"\n--- 配置第 {len(self.prizes) + 1} 个奖项 ---")
            try:
                name = input("奖项名称: ").strip()
                quantity = self._ask_quantity()
                rule = self._ask_rule()
                allow = self._ask_yes_no("是否允许重复中奖? (y/n): ")
                self.add_prize(name, quantity, rule, allow)
            except ValueError as exc:
                print(f"输入无效: {exc}")
                continue
            if len(self.prizes) >= MAX_PRIZES:
                print(f"已达到最大奖项数量 {MAX_PRIZES}。")
                break
            if not self._ask_yes_no("是否继续添加奖项? (y/n): "):
                break
        return list(self.prizes)

    def interactive_reorder(self):
        """Interactively adjust the prize order."""
        if len(self.prizes) < 2:
            return list(self.prizes)
        while True:
            print("\n当前奖项顺序:")
            for index, prize in enumerate(self.prizes, start=1):
                print(f"  {index}. {prize['name']}")
            raw = input("请输入新的顺序（用逗号分隔，例如 2,1,3）: ").strip()
            try:
                order = [int(part.strip()) - 1 for part in raw.split(",") if part.strip()]
                return self.reorder(order)
            except ValueError as exc:
                print(f"输入无效: {exc}")

    def _ask_quantity(self):
        while True:
            raw = input("奖品数量（正整数）: ").strip()
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("数量必须为正整数，请重新输入。")

    def _ask_rule(self):
        print("权重规则:")
        print("  1. 统一权重（每人概率相等）")
        print("  2. 积分权重（概率与参与积分成反比）")
        print("  3. 工龄权重（概率与工龄成正比）")
        while True:
            choice = input("请选择权重规则 (1/2/3): ").strip()
            if choice in RULE_MENU:
                return RULE_MENU[choice]
            print("无效选项，请输入 1、2 或 3。")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")
