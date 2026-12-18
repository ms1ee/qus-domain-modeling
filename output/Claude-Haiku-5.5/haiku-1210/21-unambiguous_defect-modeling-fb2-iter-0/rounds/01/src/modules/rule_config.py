"""Lottery rule configuration: prizes, weight rules, risk checks and summary."""

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "均匀加权（每人概率相等）"),
    "2": ("score", "积分加权（概率与参与积分成正比）"),
    "3": ("tenure", "工龄加权（概率与在职月数成正比）"),
}

WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class LotteryRuleConfig:
    """Holds the configured prizes in draw order."""

    MAX_PRIZES = MAX_PRIZES

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称“{name}”已存在，名称必须唯一。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置{self.MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("加权规则必须为 equal、score 或 tenure 之一。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return prize

    def move_prize(self, index, direction):
        """Move the prize at 0-based index up (-1) or down (+1) in draw order."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        target = index + direction
        if target < 0 or target >= len(self.prizes):
            raise ValueError("该奖项已在边界位置，无法继续移动。")
        self.prizes[index], self.prizes[target] = self.prizes[target], self.prizes[index]
        self.confirmed = False

    def remove_prize(self, index):
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def repeat_winner_risk(self):
        """A repeat-winner risk exists when a prize allowing repeats is followed by another prize.

        Winners of such a prize stay in the candidate pool for subsequent prizes,
        so the same person may win more than one prize.
        """
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def to_engine_prizes(self):
        return [dict(p) for p in self.prizes]

    def summary_text(self):
        lines = [
            "========== 抽奖规则摘要 ==========",
            f"奖项总数: {len(self.prizes)} / {self.MAX_PRIZES}",
            "抽取顺序  奖项名称          数量  加权规则      允许重复中奖",
        ]
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "是" if prize["allow_duplicate"] else "否"
            lines.append(
                f"{index:>8}  {prize['name']:<14}  {prize['quantity']:>4}  "
                f"{WEIGHT_RULE_LABELS[prize['weight_rule']]:<10}  {repeat_text}"
            )
        if self.repeat_winner_risk():
            lines.append(
                "风险提示: 存在允许重复中奖的奖项，其中奖人员可能在后续奖项中再次被抽中，"
                "同一人员可能获得多个奖项。"
            )
        else:
            lines.append("重复中奖风险: 未发现。")
        lines.append("==================================")
        return "\n".join(lines)

    def confirm(self):
        if not self.prizes:
            raise ValueError("至少需要配置一个奖项才能确认规则。")
        self.confirmed = True


def show_prizes(config, print_func=print):
    print_func(f"\n当前已配置奖项（{len(config.prizes)}/{MAX_PRIZES}）:")
    if not config.prizes:
        print_func("  （暂无奖项）")
        return
    for index, prize in enumerate(config.prizes, start=1):
        repeat_text = "允许" if prize["allow_duplicate"] else "不允许"
        print_func(
            f"  {index}. {prize['name']} | 数量 {prize['quantity']} | "
            f"{WEIGHT_RULE_LABELS[prize['weight_rule']]} | {repeat_text}重复中奖"
        )


def prompt_new_prize(config, input_func=input):
    name = input_func("奖项名称（需唯一）: ").strip()
    quantity_text = input_func("奖项数量（正整数）: ").strip()
    if not quantity_text.isdigit() or int(quantity_text) <= 0:
        raise ValueError("奖项数量必须为正整数。")
    print("加权规则:")
    for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
        print(f"  {key}. {label}")
    choice = input_func("请选择加权规则 (1/2/3): ").strip()
    if choice not in WEIGHT_RULE_OPTIONS:
        raise ValueError("加权规则选择无效。")
    repeat_text = input_func("是否允许重复中奖 (y/n): ").strip().lower()
    if repeat_text not in ("y", "n", "yes", "no"):
        raise ValueError("请输入 y 或 n。")
    config.add_prize(
        name,
        int(quantity_text),
        WEIGHT_RULE_OPTIONS[choice][0],
        repeat_text in ("y", "yes"),
    )
    print("奖项已添加。")


def _parse_index(text, count):
    text = text.strip()
    if not text.isdigit() or not (1 <= int(text) <= count):
        raise ValueError(f"请输入1到{count}之间的序号。")
    return int(text) - 1


def configure_interactively(config, input_func=input, print_func=print):
    """Interactive rule configuration loop.

    Returns True once the user confirms the rule summary, False never (loops until confirmed).
    """
    while True:
        show_prizes(config, print_func)
        print_func("1. 添加奖项\n2. 调整奖项顺序\n3. 删除奖项\n4. 完成配置并查看摘要")
        choice = input_func("请选择: ").strip()
        try:
            if choice == "1":
                if len(config.prizes) >= MAX_PRIZES:
                    print_func(f"最多只能配置{MAX_PRIZES}个奖项。")
                    continue
                prompt_new_prize(config, input_func)
            elif choice == "2":
                if len(config.prizes) < 2:
                    print_func("至少需要两个奖项才能调整顺序。")
                    continue
                index = _parse_index(input_func("请输入要调整的奖项序号: "), len(config.prizes))
                direction_text = input_func("向上移动输入 u，向下移动输入 d: ").strip().lower()
                if direction_text == "u":
                    config.move_prize(index, -1)
                elif direction_text == "d":
                    config.move_prize(index, 1)
                else:
                    raise ValueError("请输入 u 或 d。")
                print_func("抽取顺序已调整。")
            elif choice == "3":
                if not config.prizes:
                    print_func("暂无可删除的奖项。")
                    continue
                index = _parse_index(input_func("请输入要删除的奖项序号: "), len(config.prizes))
                removed = config.remove_prize(index)
                print_func(f"已删除奖项“{removed['name']}”。")
            elif choice == "4":
                if not config.prizes:
                    print_func("至少需要配置一个奖项。")
                    continue
                print_func(config.summary_text())
                confirm_text = input_func("确认以上规则并进入抽奖流程? (y/n): ").strip().lower()
                if confirm_text in ("y", "yes"):
                    config.confirm()
                    return True
                print_func("已取消确认，可继续修改规则。")
            else:
                print_func("无效选项，请重新输入。")
        except ValueError as exc:
            print_func(f"输入无效: {exc}")
