"""Lottery rule configuration: prizes, weighting rules, order and confirmation."""

MAX_PRIZES = 5

WEIGHT_RULE_CHOICES = {
    "1": ("equal", "均等权重：每位员工中奖概率相同"),
    "2": ("score", "积分权重：中奖概率与参与积分成正比"),
    "3": ("tenure", "工龄权重：中奖概率与工龄成正比"),
}
WEIGHT_RULE_NAMES = {
    "equal": "均等权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class RuleConfigurator:
    """Interactive configuration of prizes and lottery rules."""

    def configure_prizes(self, headcount):
        """Ask the user to configure up to MAX_PRIZES prizes; returns a list of prize dicts."""
        prizes = []
        print("\n=== 奖项配置（最多 {} 个奖项）===".format(MAX_PRIZES))
        while True:
            prizes.append(self._input_prize(len(prizes) + 1, prizes))
            if len(prizes) >= MAX_PRIZES:
                print("已达到最大奖项数量（{}）。".format(MAX_PRIZES))
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break
        return prizes

    def _input_prize(self, index, existing):
        existing_names = {p["name"] for p in existing}
        print("\n--- 配置第 {} 个奖项 ---".format(index))
        while True:
            name = input("奖项名称（必须唯一）: ").strip()
            if not name:
                print("奖项名称不能为空，请重新输入。")
            elif name in existing_names:
                print("奖项名称已存在，请重新输入。")
            else:
                break
        quantity = self._input_positive_int("名额数量（正整数）: ")
        print("权重规则：")
        for key, (_, label) in WEIGHT_RULE_CHOICES.items():
            print("  {}. {}".format(key, label))
        while True:
            choice = input("请选择权重规则 (1/2/3): ").strip()
            if choice in WEIGHT_RULE_CHOICES:
                weight_rule = WEIGHT_RULE_CHOICES[choice][0]
                break
            print("无效选择，请输入 1、2 或 3。")
        print("说明：若不允许重复中奖，本奖项的获奖者将从后续奖项的候选池中移除。")
        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _input_positive_int(self, prompt):
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("请输入正整数。")
                continue
            if value > 0:
                return value
            print("数量必须为正整数。")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def print_prizes(self, prizes):
        """Print the prize list."""
        for index, prize in enumerate(prizes, start=1):
            print("  {}. {} | 名额：{} | 权重规则：{} | 允许重复中奖：{}".format(
                index,
                prize["name"],
                prize["quantity"],
                WEIGHT_RULE_NAMES[prize["weight_rule"]],
                "是" if prize["allow_duplicate"] else "否",
            ))

    def adjust_order(self, prizes):
        """Allow the user to change the draw order of prizes; returns the ordered list."""
        if len(prizes) < 2:
            return prizes
        print("\n当前奖项抽取顺序：")
        self.print_prizes(prizes)
        if not self._ask_yes_no("是否调整奖项抽取顺序？(y/n): "):
            return prizes
        count = len(prizes)
        while True:
            raw = input("请输入新顺序（1-{} 的序号，用逗号分隔，如 2,1,3）: ".format(count)).strip()
            raw = raw.replace("，", ",")
            try:
                order = [int(part) for part in raw.split(",")]
            except ValueError:
                print("格式错误，请输入逗号分隔的序号。")
                continue
            if sorted(order) == list(range(1, count + 1)):
                return [prizes[i - 1] for i in order]
            print("顺序无效，每个序号必须恰好出现一次。")

    def build_summary(self, prizes, headcount):
        """Rule summary text, including repeat-winner risk warnings."""
        lines = ["\n=== 抽奖规则摘要 ===", "奖项列表："]
        for index, prize in enumerate(prizes, start=1):
            lines.append("  {}. {} | 名额：{} | 权重规则：{} | 允许重复中奖：{}".format(
                index,
                prize["name"],
                prize["quantity"],
                WEIGHT_RULE_NAMES[prize["weight_rule"]],
                "是" if prize["allow_duplicate"] else "否",
            ))
        total_quantity = sum(p["quantity"] for p in prizes)
        lines.append("奖项总数：{}".format(len(prizes)))
        lines.append("名额总数：{}".format(total_quantity))
        lines.append("员工人数：{}".format(headcount))

        repeat_prizes = [p["name"] for p in prizes if p["allow_duplicate"]]
        if repeat_prizes:
            lines.append("⚠ 重复中奖风险：以下奖项允许重复中奖，同一员工可能在多个奖项中再次中奖："
                         + "、".join(repeat_prizes))
        else:
            lines.append("无重复中奖风险：所有奖项均不允许重复中奖。")
        if total_quantity > headcount:
            lines.append("⚠ 警告：名额总数超过员工人数，后续奖项可能因候选人不足而终止。")
        return "\n".join(lines)

    def confirm(self, prizes, headcount):
        """Show the rule summary and ask for confirmation to start the draw."""
        print(self.build_summary(prizes, headcount))
        return self._ask_yes_no("\n确认以上规则并开始抽奖？(y/n): ")
