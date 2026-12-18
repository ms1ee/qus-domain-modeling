"""Lottery rule configuration: prizes, summary, ordering and confirmation."""


class RuleConfigurator:
    """Interactive configuration of up to five prizes."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "均匀加权"),
        "2": ("score", "积分加权"),
        "3": ("tenure", "工龄加权"),
    }
    WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_OPTIONS.values()}

    def configure(self, total_count):
        """Run the configuration dialogue.

        Returns the confirmed list of prize dicts (keys: name, quantity,
        weight_rule, allow_duplicate), or None if the user cancels.
        """
        prizes = []
        print("\n===== 奖项配置 =====")
        print("权重规则说明:")
        print("  均匀加权: 每位员工中奖概率相等")
        print("  积分加权: 中奖概率与参与积分成正比")
        print("  工龄加权: 中奖概率与工龄（月）成正比")
        print("  单个员工权重 = 个人指标值 / 总指标值")

        while True:
            prizes.append(self._input_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print(f"已达到最多奖项数量（{self.MAX_PRIZES}个）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        while True:
            self._print_summary(prizes, total_count)
            choice = self._ask("请选择 [y确认开始抽奖 / r调整奖项顺序 / n取消]: ").lower()
            if choice == "y":
                return prizes
            if choice == "r":
                self._reorder(prizes)
            elif choice == "n":
                print("已取消抽奖。")
                return None
            else:
                print("无效输入，请重新选择。")

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt):
        answer = self._ask(prompt).lower()
        return answer in ("y", "yes", "是")

    def _input_prize(self, existing):
        existing_names = {prize["name"] for prize in existing}

        while True:
            name = self._ask("奖项名称: ")
            if not name:
                print("奖项名称不能为空。")
                continue
            if name in existing_names:
                print("奖项名称必须唯一，该名称已存在。")
                continue
            break

        while True:
            text = self._ask("奖项数量（正整数）: ")
            try:
                quantity = int(text)
            except ValueError:
                print("数量必须为整数。")
                continue
            if quantity <= 0:
                print("数量必须为正整数。")
                continue
            break

        print("权重规则:")
        for key, (_, label) in self.WEIGHT_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = self._ask("请选择权重规则 (1/2/3): ")
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice][0]
                break
            print("无效选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no(
            "是否允许重复中奖（该奖项的中奖者可在后续奖项中再次中奖）？(y/n): "
        )

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        if len(prizes) < 2:
            print("只有一个奖项，无需调整顺序。")
            return
        while True:
            self._print_prize_list(prizes)
            try:
                src = int(self._ask("输入要移动的奖项序号（0返回）: "))
            except ValueError:
                print("请输入有效序号。")
                continue
            if src == 0:
                return
            if not 1 <= src <= len(prizes):
                print("序号超出范围。")
                continue
            try:
                dst = int(self._ask("输入移动到的目标位置: "))
            except ValueError:
                print("请输入有效位置。")
                continue
            if not 1 <= dst <= len(prizes):
                print("位置超出范围。")
                continue
            prize = prizes.pop(src - 1)
            prizes.insert(dst - 1, prize)
            print("奖项顺序已更新。")
            return

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def _print_prize_list(self, prizes):
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")

    def _print_summary(self, prizes, total_count):
        print("\n===== 规则摘要 =====")
        print(f"奖项总数: {len(prizes)}")
        print(f"{'序号':<6}{'奖项名称':<16}{'数量':<8}{'权重规则':<12}{'允许重复中奖'}")
        total_quantity = 0
        for index, prize in enumerate(prizes, start=1):
            total_quantity += prize["quantity"]
            print(
                f"{index:<6}{prize['name']:<16}{prize['quantity']:<8}"
                f"{self.WEIGHT_LABELS[prize['weight_rule']]:<12}"
                f"{'是' if prize['allow_duplicate'] else '否'}"
            )
        print(f"奖品总数量: {total_quantity}（参与人数: {total_count}）")
        if total_quantity > total_count:
            print("警告：奖品总数量超过名单人数，部分奖项可能无法抽满。")
        if any(prize["allow_duplicate"] for prize in prizes):
            print("风险提示：存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖。")
