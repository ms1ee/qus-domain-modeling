"""Lottery rule configuration: prizes, weighting rules, ordering and confirmation."""

WEIGHT_CHOICES = {
    "1": ("equal", "均匀加权（每人概率相等）"),
    "2": ("score", "积分加权（概率正比于参与积分）"),
    "3": ("tenure", "工龄加权（概率正比于在职月数）"),
}

WEIGHT_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


class RuleConfigurator:
    """Interactively configures prizes and returns the confirmed rule list."""

    MAX_PRIZES = 5

    def configure(self, employees):
        """Return a list of prize dicts once confirmed, or None if cancelled."""
        prizes = []
        print("\n----- 抽奖规则配置（最多 5 个奖项）-----")

        while len(prizes) < self.MAX_PRIZES:
            prizes.append(self._input_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print("已达到奖项数量上限（5 个）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        if not prizes:
            return None

        self._adjust_order(prizes)
        self._show_summary(prizes, len(employees))

        if self._ask_yes_no("确认以上规则并开始抽奖？(y/n): "):
            return prizes
        print("未确认规则，已取消本次抽奖配置。")
        return None

    # ------------------------------------------------------------------ input
    def _input_prize(self, existing):
        existing_names = {prize["name"] for prize in existing}

        while True:
            name = input("请输入奖项名称: ").strip()
            if not name:
                print("奖项名称不能为空。")
                continue
            if name in existing_names:
                print("奖项名称已存在，请使用唯一的名称。")
                continue
            break

        while True:
            text = input("请输入奖项数量（正整数）: ").strip()
            try:
                quantity = int(text)
            except ValueError:
                print("数量必须为正整数。")
                continue
            if quantity <= 0:
                print("数量必须为正整数。")
                continue
            break

        print("请选择加权规则：")
        for key, (_, label) in WEIGHT_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("请选择 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice][0]
                break
            print("无效的选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _adjust_order(self, prizes):
        """Let the user move prizes up or down before the draw."""
        while True:
            print("\n当前抽奖顺序：")
            self._print_prize_list(prizes)
            text = input("调整顺序：u<序号>=上移, d<序号>=下移, 回车=完成: ").strip().lower()
            if not text:
                return
            if len(text) < 2 or text[0] not in ("u", "d") or not text[1:].isdigit():
                print("输入格式无效，请使用 u2 或 d3 这样的格式。")
                continue
            index = int(text[1:]) - 1
            if index < 0 or index >= len(prizes):
                print("序号超出范围。")
                continue
            if text[0] == "u":
                if index == 0:
                    print("该奖项已在最前面。")
                    continue
                prizes[index - 1], prizes[index] = prizes[index], prizes[index - 1]
            else:
                if index == len(prizes) - 1:
                    print("该奖项已在最后面。")
                    continue
                prizes[index + 1], prizes[index] = prizes[index], prizes[index + 1]

    # ------------------------------------------------------------------ summary
    def _show_summary(self, prizes, participant_count):
        print("\n----- 抽奖规则摘要 -----")
        self._print_prize_list(prizes)
        total_quantity = sum(prize["quantity"] for prize in prizes)
        print(f"奖项总数：{len(prizes)}")
        print(f"计划抽取总人数：{total_quantity}（参与人数：{participant_count}）")

        if total_quantity > participant_count:
            print("提示：计划抽取人数超过参与人数，后续奖项可能因候选人不足而终止。")

        if self._has_repeat_risk(prizes):
            print(
                "警告：存在重复中奖风险——前面允许重复中奖的奖项，其中奖者可能在后续奖项中再次中奖。"
            )
        else:
            print("重复中奖风险：无。")

    @staticmethod
    def _has_repeat_risk(prizes):
        return any(prize["allow_duplicate"] for prize in prizes[:-1])

    @staticmethod
    def _print_prize_list(prizes):
        print(f"{'序号':>4}  {'奖项名称':<16} {'数量':>6}  {'加权规则':<10} {'允许重复中奖':<10}")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index:>4}  {prize['name']:<16} {prize['quantity']:>6}  "
                f"{WEIGHT_LABELS[prize['weight_rule']]:<10} "
                f"{'是' if prize['allow_duplicate'] else '否':<10}"
            )

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")
