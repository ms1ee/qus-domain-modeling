"""Lottery rule configuration: prizes, weighting rules and confirmation."""

from utils.formatting import format_table

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_LABELS = {
    "equal": "均匀加权",
    "score": "积分加权",
    "tenure": "工龄加权",
}


def _prompt(text):
    return input(text).strip()


class RuleConfig:
    """Holds the configured prizes and handles interactive configuration."""

    def __init__(self):
        self.prizes = []
        self.confirmed = False

    # ---------------------------------------------------------------- editing
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validating every field. Raises ValueError on error."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能添加 {MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("无效的加权规则。")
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

    def remove_prize(self, index):
        """Remove the prize at a 0-based index."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        removed = self.prizes.pop(index)
        self.confirmed = False
        return removed

    def reorder(self, new_order):
        """Reorder prizes. new_order is a list of 1-based indices (permutation)."""
        n = len(self.prizes)
        if sorted(new_order) != list(range(1, n + 1)):
            raise ValueError(f"顺序必须是 1 到 {n} 的一个排列，例如 {','.join(map(str, range(n, 0, -1)))}。")
        self.prizes = [self.prizes[i - 1] for i in new_order]
        self.confirmed = False

    def reorder_from_text(self, text):
        """Parse text such as '2,1,3' and reorder prizes."""
        try:
            order = [int(part) for part in text.replace(" ", "").split(",") if part]
        except ValueError:
            raise ValueError("顺序格式错误，请输入类似 2,1,3 的数字序列。")
        self.reorder(order)

    # ----------------------------------------------------------------- queries
    def has_repeat_risk(self):
        """True if any prize allows the same employee to win more than once."""
        return any(p["allow_duplicate"] for p in self.prizes)

    def summary_text(self):
        """Return the rule summary as text."""
        lines = ["\n=== 抽奖规则摘要 ==="]
        lines.append(f"奖项总数: {len(self.prizes)}")
        if not self.prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)
        rows = [
            [i, p["name"], p["quantity"], WEIGHT_RULE_LABELS[p["weight_rule"]],
             "是" if p["allow_duplicate"] else "否"]
            for i, p in enumerate(self.prizes, start=1)
        ]
        lines.append(format_table(["顺序", "奖项", "数量", "加权规则", "允许重复中奖"], rows))
        if self.has_repeat_risk():
            lines.append("警告：存在重复中奖风险——部分奖项允许同一员工重复中奖。")
        else:
            lines.append("无重复中奖风险（所有奖项均不允许重复中奖）。")
        return "\n".join(lines)

    # ------------------------------------------------------- interactive setup
    def configure_interactive(self):
        """Interactively configure prizes. Returns True if the user confirmed."""
        self.prizes = []
        self.confirmed = False
        print("\n=== 抽奖规则配置 ===")
        print(f"最多可添加 {MAX_PRIZES} 个奖项。")
        print("加权规则说明：")
        print("  1 - 均匀加权：每位员工中奖概率相同。")
        print("  2 - 积分加权：概率与参与积分成正比。")
        print("  3 - 工龄加权：概率与工龄（月）成正比。")
        print("  个体权重 = 个体指标值 / 总指标值")

        while True:
            index = len(self.prizes) + 1
            print(f"\n--- 配置第 {index} 个奖项 ---")
            try:
                name = _prompt("奖项名称: ")
                quantity_text = _prompt("奖项数量（正整数）: ")
                if not quantity_text.isdigit():
                    raise ValueError("奖项数量必须为正整数。")
                quantity = int(quantity_text)
                weight_rule = self._read_weight_rule()
                allow_duplicate = self._read_yes_no("是否允许重复中奖? (y/n): ")
                self.add_prize(name, quantity, weight_rule, allow_duplicate)
            except ValueError as error:
                print(f"错误：{error} 请重新配置该奖项。")
                continue

            if len(self.prizes) >= MAX_PRIZES:
                print(f"已达到最大奖项数量（{MAX_PRIZES}）。")
                break
            if not self._read_yes_no("是否继续添加奖项? (y/n): "):
                break

        print(self.summary_text())
        order_text = _prompt("如需调整奖项顺序，请输入新顺序（如 2,1,3），直接回车跳过: ")
        if order_text:
            try:
                self.reorder_from_text(order_text)
                print(self.summary_text())
            except ValueError as error:
                print(f"错误：{error} 顺序保持不变。")

        if not self._read_yes_no("确认以上规则并进入抽奖流程? (y/n): "):
            self.prizes = []
            self.confirmed = False
            print("已取消本次规则配置。")
            return False

        self.confirmed = True
        print("规则已确认。")
        return True

    @staticmethod
    def _read_weight_rule():
        print("请选择加权规则: 1-均匀加权  2-积分加权  3-工龄加权")
        choice = _prompt("输入编号 (1/2/3): ")
        if choice not in WEIGHT_RULE_OPTIONS:
            raise ValueError("无效的加权规则选项。")
        return WEIGHT_RULE_OPTIONS[choice]

    @staticmethod
    def _read_yes_no(text):
        while True:
            answer = _prompt(text).lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")
