"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "均匀加权（每人概率相等）"),
    "2": ("score", "积分加权（概率正比于参与积分）"),
    "3": ("tenure", "工龄加权（概率正比于入职月数）"),
}

WEIGHT_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


def has_repeat_risk(prizes):
    """Return True if a single person could win more than one prize."""
    return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)


class RuleConfigurator:
    """Guides the user through configuring prizes and their weighting rules."""

    def configure(self, employees=None):
        """Interactively configure prizes. Returns a rule dict, or None if cancelled."""
        print("\n========== 抽奖规则配置 ==========")
        prizes = []
        while len(prizes) < MAX_PRIZES:
            prize = self._ask_prize(prizes)
            prizes.append(prize)
            print(f"已添加奖项：{prize['name']}（当前共 {len(prizes)} 个）")
            if len(prizes) >= MAX_PRIZES:
                print(f"已达到最大奖项数量（{MAX_PRIZES}个）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        prizes = self._reorder(prizes)
        self.print_summary(prizes)

        if not self._ask_yes_no("确认以上规则并保存？(y/n): "):
            print("已取消规则配置。")
            return None

        return {
            "prizes": prizes,
            "total_prizes": len(prizes),
            "repeat_winner_risk": has_repeat_risk(prizes),
            "confirmed": True,
        }

    def _ask_prize(self, existing):
        existing_names = {p["name"] for p in existing}
        while True:
            name = input("请输入奖项名称: ").strip()
            if not name:
                print("奖项名称不能为空，请重新输入。")
                continue
            if name in existing_names:
                print("奖项名称已存在，请输入唯一的名称。")
                continue
            break

        quantity = self._ask_positive_int("请输入奖项数量（正整数）: ")

        print("请选择加权规则：")
        for key, (_, label) in WEIGHT_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("请输入编号 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice][0]
                break
            print("无效的编号，请重新输入。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        if len(prizes) < 2:
            return prizes
        if not self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            return prizes
        while True:
            print("当前抽取顺序：")
            for index, prize in enumerate(prizes, start=1):
                print(f"  {index}. {prize['name']}")
            raw = input("请输入新的顺序编号（例如 2 1 3）: ").strip()
            try:
                order = [int(item) for item in raw.split()]
            except ValueError:
                print("输入格式错误，请输入数字编号。")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                print("编号必须包含全部奖项且不能重复，请重新输入。")
                continue
            return [prizes[i - 1] for i in order]

    def print_summary(self, prizes):
        """Print the rule summary including repeat-winner risk warning."""
        print("\n---------- 规则摘要 ----------")
        print(f"{'顺序':<6}{'奖项':<16}{'数量':<8}{'加权规则':<12}{'允许重复中奖':<12}")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index:<6}{prize['name']:<16}{prize['quantity']:<8}"
                f"{WEIGHT_LABELS[prize['weight_rule']]:<12}"
                f"{'是' if prize['allow_duplicate'] else '否':<12}"
            )
        print(f"奖项总数：{len(prizes)}")
        if has_repeat_risk(prizes):
            print("[警告] 存在允许重复中奖的奖项，同一员工可能在多个奖项中中奖。")
        print("------------------------------")

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _ask_positive_int(self, prompt):
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("请输入正整数。")
                continue
            if value <= 0:
                print("数量必须为正整数。")
                continue
            return value
