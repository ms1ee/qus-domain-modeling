"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "平均加权(uniform)",
    "score": "积分加权(points)",
    "tenure": "工龄加权(tenure)",
}


class RuleConfigurator:
    """Collects prize definitions from the user."""

    def __init__(self):
        self.prizes = []

    def configure(self):
        """Interactively configure prizes. Returns a list of prize dicts, or None if cancelled."""
        self.prizes = []
        print("\n=== 抽奖规则配置 ===")
        print(f"最多可配置 {MAX_PRIZES} 个奖项。直接回车可结束添加。")

        while len(self.prizes) < MAX_PRIZES:
            name = input(f"\n第 {len(self.prizes) + 1} 个奖项名称: ").strip()
            if not name:
                if self.prizes:
                    break
                print("错误：至少需要配置一个奖项。")
                continue
            if any(prize["name"] == name for prize in self.prizes):
                print("错误：奖项名称已存在，请使用唯一的名称。")
                continue

            quantity = self._read_positive_int("奖项数量（正整数）: ")
            weight_rule = self._read_weight_rule()
            allow_duplicate = self._read_yes_no("是否允许重复中奖？(y/n): ")

            self.prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            })
            print(f"已添加奖项：{name}")

        if len(self.prizes) >= MAX_PRIZES:
            print(f"已达到最大奖项数量（{MAX_PRIZES}个）。")

        self.print_summary()

        if self._read_yes_no("是否调整奖项抽取顺序？(y/n): "):
            self._adjust_order()

        if not self._read_yes_no("确认以上规则并开始抽奖？(y/n): "):
            return None
        return [dict(prize) for prize in self.prizes]

    def has_repeat_risk(self):
        """True if any prize allows repeated winners."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    def print_summary(self):
        print("\n--- 规则汇总 ---")
        print(f"{'顺序':<6}{'奖项名称':<16}{'数量':<8}{'权重规则':<20}{'允许重复中奖'}")
        for index, prize in enumerate(self.prizes, 1):
            print(
                f"{index:<6}{prize['name']:<16}{prize['quantity']:<8}"
                f"{WEIGHT_LABELS[prize['weight_rule']]:<20}"
                f"{'是' if prize['allow_duplicate'] else '否'}"
            )
        print(f"奖项总数：{len(self.prizes)}")
        if self.has_repeat_risk():
            print("[风险提示] 存在允许重复中奖的奖项：同一员工可能在多个奖项中中奖。")

    def _adjust_order(self):
        while True:
            self.print_summary()
            raw = input("输入“序号 目标位置”调整顺序（如 3 1），回车完成: ").strip()
            if not raw:
                break
            parts = raw.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("错误：格式不正确，请输入两个数字，例如 3 1。")
                continue
            src, dst = int(parts[0]), int(parts[1])
            total = len(self.prizes)
            if not (1 <= src <= total and 1 <= dst <= total):
                print(f"错误：序号必须在 1 到 {total} 之间。")
                continue
            item = self.prizes.pop(src - 1)
            self.prizes.insert(dst - 1, item)

    def _read_positive_int(self, prompt):
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("错误：请输入正整数。")

    def _read_weight_rule(self):
        print("权重规则：1. 平均加权（每人机会相等）")
        print("          2. 积分加权（概率正比于参与积分）")
        print("          3. 工龄加权（概率正比于在职月数）")
        while True:
            choice = input("请选择权重规则 (1/2/3): ").strip()
            if choice in WEIGHT_OPTIONS:
                return WEIGHT_OPTIONS[choice]
            print("错误：请输入 1、2 或 3。")

    def _read_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("错误：请输入 y 或 n。")
