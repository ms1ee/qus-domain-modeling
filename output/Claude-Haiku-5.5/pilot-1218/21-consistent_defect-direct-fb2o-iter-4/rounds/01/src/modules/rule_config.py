"""Interactive lottery rule configuration."""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "均等权重 (uniform: every employee has equal chance)",
    "score": "积分权重 (points: probability inversely proportional to points)",
    "tenure": "任职时长权重 (tenure: probability proportional to months of employment)",
}
MAX_PRIZES = 5


def ask_yes_no(prompt, default=False):
    suffix = "(Y/n)" if default else "(y/N)"
    while True:
        raw = input(f"{prompt} {suffix}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("请输入 y 或 n。")


class RuleConfigurator:
    """Collects prize definitions from the user."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(p) for p in self._prizes]

    def clear(self):
        self._prizes = []

    def configure(self):
        """Interactively add up to MAX_PRIZES prizes. Returns True if any were added."""
        print("\n----- 权重规则说明 (Weighting rules) -----")
        for key, label in WEIGHT_CHOICES.items():
            print(f"{key}. {WEIGHT_LABELS[label]}")
        print(f"最多可配置 {MAX_PRIZES} 个奖项。")

        while len(self._prizes) < MAX_PRIZES:
            self._add_prize()
            if len(self._prizes) >= MAX_PRIZES:
                print("已达到最大奖项数量。")
                break
            if not ask_yes_no("是否继续添加奖项？", default=False):
                break
        return bool(self._prizes)

    def _add_prize(self):
        name = self._ask_name()
        quantity = self._ask_quantity()
        rule = self._ask_rule()
        allow_duplicate = ask_yes_no("是否允许重复中奖？", default=False)
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"已添加奖项：{name}")

    def _ask_name(self):
        existing = {p["name"] for p in self._prizes}
        while True:
            name = input("请输入奖项名称 (Prize name): ").strip()
            if not name:
                print("奖项名称不能为空。")
            elif name in existing:
                print("奖项名称必须唯一，请重新输入。")
            else:
                return name

    @staticmethod
    def _ask_quantity():
        while True:
            raw = input("请输入奖项数量（正整数） (Quantity): ").strip()
            try:
                value = int(raw)
            except ValueError:
                print("数量必须为整数。")
                continue
            if value <= 0:
                print("数量必须为正整数。")
                continue
            return value

    @staticmethod
    def _ask_rule():
        while True:
            print("请选择权重规则 (Weight rule):")
            for key in ("1", "2", "3"):
                print(f"  {key}. {WEIGHT_LABELS[WEIGHT_CHOICES[key]]}")
            raw = input("选择 (Select): ").strip()
            if raw in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[raw]
            print("无效选择。")

    def reorder(self):
        """Allow the user to adjust the draw order of prizes."""
        if len(self._prizes) < 2:
            return
        while True:
            print("\n当前奖项顺序 (Current draw order):")
            for i, p in enumerate(self._prizes, 1):
                print(f"  {i}. {p['name']} (x{p['quantity']})")
            raw = input("请输入新的顺序序号，以空格分隔（回车保持不变）: ").strip()
            if not raw:
                return
            try:
                order = [int(x) for x in raw.replace(",", " ").split()]
            except ValueError:
                print("请输入数字序号。")
                continue
            if sorted(order) != list(range(1, len(self._prizes) + 1)):
                print("序号必须包含全部奖项且不重复。")
                continue
            self._prizes = [self._prizes[i - 1] for i in order]
            return

    def summary_lines(self):
        lines = ["奖项列表 (Prize list):"]
        for i, p in enumerate(self._prizes, 1):
            dup = "允许重复" if p["allow_duplicate"] else "不允许重复"
            lines.append(
                f"  {i}. {p['name']} | 数量={p['quantity']} | "
                f"权重={WEIGHT_LABELS[p['weight_rule']].split(' ')[0]} | {dup}"
            )
        lines.append(f"奖项总数 (Total prizes): {len(self._prizes)}")
        return lines

    def duplicate_risk(self):
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def to_engine_prizes(self):
        return [
            {
                "name": p["name"],
                "quantity": p["quantity"],
                "weight_rule": p["weight_rule"],
                "allow_duplicate": p["allow_duplicate"],
            }
            for p in self._prizes
        ]
