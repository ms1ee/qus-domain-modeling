MAX_PRIZES = 5
WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_DESCRIPTIONS = {
    "equal": "均等加权（Uniform weighting）：每位员工中奖概率相等。",
    "score": "积分加权（Points-based weighting）：中奖概率与参与积分成反比。",
    "tenure": "工龄加权（Tenure-based weighting）：中奖概率与工龄月数成正比，"
              "权重 = 个体指标值 / 总指标值。",
}
WEIGHT_RULE_LABELS = {
    "equal": "均等加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class LotteryConfigurator:
    """Configures prizes and rules for the lottery."""

    def __init__(self):
        self.prizes = []
        self.repeat_winner_risk = False
        self.confirmed = False

    @staticmethod
    def detect_repeat_winner_risk(prizes):
        """Risk exists when more than one prize is configured and any prize allows repeat wins."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError("奖项名称必须唯一。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_DESCRIPTIONS:
            raise ValueError("加权规则无效。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        self._refresh()
        return prize

    def reorder(self, new_order):
        """new_order: list of 1-based positions representing the new prize order."""
        if sorted(new_order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("顺序无效，必须包含每个奖项的序号且不重复。")
        self.prizes = [self.prizes[i - 1] for i in new_order]
        self._refresh()

    def _refresh(self):
        self.repeat_winner_risk = self.detect_repeat_winner_risk(self.prizes)
        self.confirmed = False

    def summary_text(self):
        lines = [
            "=== 抽奖规则摘要 ===",
            f"奖项总数：{len(self.prizes)}",
        ]
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | 数量：{prize['quantity']} | "
                f"加权规则：{WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"允许重复中奖：{'是' if prize['allow_duplicate'] else '否'}"
            )
        if self.repeat_winner_risk:
            lines.append("提醒：存在重复中奖风险（允许重复中奖的奖项可能使同一员工在多个奖项中中奖）。")
        return "\n".join(lines)

    def configure_interactively(self):
        """Walk the user through prize configuration. Returns True if the user confirmed."""
        self.prizes = []
        self._refresh()

        print("\n加权规则说明：")
        for description in WEIGHT_RULE_DESCRIPTIONS.values():
            print(f"  - {description}")

        while len(self.prizes) < MAX_PRIZES:
            print(f"\n--- 配置第 {len(self.prizes) + 1} 个奖项（最多 {MAX_PRIZES} 个）---")
            name = self._ask_prize_name()
            quantity = self._ask_quantity()
            rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
            self.add_prize(name, quantity, rule, allow_duplicate)
            if len(self.prizes) >= MAX_PRIZES:
                print(f"已达到最大奖项数量（{MAX_PRIZES}）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        print()
        print(self.summary_text())

        if self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            self._ask_reorder()
            print()
            print(self.summary_text())

        if self._ask_yes_no("确认以上规则并进入抽奖流程？(y/n): "):
            self.confirmed = True
        else:
            self.confirmed = False
            print("已取消确认，抽奖规则未生效。")
        return self.confirmed

    def _ask_prize_name(self):
        while True:
            name = input("奖项名称（需唯一）：").strip()
            if not name:
                print("奖项名称不能为空。")
                continue
            if any(p["name"] == name for p in self.prizes):
                print("奖项名称已存在，请重新输入。")
                continue
            return name

    @staticmethod
    def _ask_quantity():
        while True:
            text = input("奖项数量（正整数）：").strip()
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数。")
                continue
            if value > 0:
                return value
            print("请输入正整数。")

    @staticmethod
    def _ask_weight_rule():
        print("加权规则：1) 均等加权  2) 积分加权  3) 工龄加权")
        while True:
            choice = input("请选择加权规则（1/2/3）：").strip()
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice]
            print("无效选择，请输入 1、2 或 3。")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _ask_reorder(self):
        count = len(self.prizes)
        while True:
            text = input(f"请输入新的顺序（1-{count} 的序号，逗号分隔）：").strip()
            try:
                order = [int(part.strip()) for part in text.split(",") if part.strip()]
                self.reorder(order)
                return
            except ValueError as exc:
                print(f"顺序无效：{exc}")
