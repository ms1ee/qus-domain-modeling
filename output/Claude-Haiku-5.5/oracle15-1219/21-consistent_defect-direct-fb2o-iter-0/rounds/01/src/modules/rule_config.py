"""Lottery rule configuration: prizes, ordering, risk warning and confirmation."""


class RuleConfigurator:
    """Collects prize definitions from the user and validates them."""

    MAX_PRIZES = 5
    RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
    RULE_LABELS = {
        "equal": "Uniform weighting (均匀权重)",
        "score": "Points-based weighting (积分权重，与积分成反比)",
        "tenure": "Tenure-based weighting (工龄权重，与工龄成正比)",
    }

    def __init__(self) -> None:
        self.prizes = []

    # ------------------------------------------------------------------
    def get_prizes(self) -> list:
        return [dict(p) for p in self.prizes]

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible if any prize after the first allows duplicates."""
        return any(p["allow_duplicate"] for p in self.prizes[1:])

    def summary_text(self) -> str:
        lines = ["", "========== Rule Summary ==========", "Prize list:"]
        for idx, prize in enumerate(self.prizes, 1):
            dup = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {idx}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weighting: {self.RULE_LABELS[prize['weight_rule']]} | "
                f"repeat allowed: {dup}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_risk():
            risky = [p["name"] for p in self.prizes[1:] if p["allow_duplicate"]]
            lines.append(
                "WARNING: Repeated winners are possible. Prize(s) allowing repeats: "
                + ", ".join(risky)
            )
        else:
            lines.append("No risk of repeated winners detected.")
        lines.append("===================================")
        return "\n".join(lines)

    def move_prize(self, index: int, up: bool) -> bool:
        """Move the prize at zero-based index up or down. Returns True if moved."""
        target = index - 1 if up else index + 1
        if not (0 <= index < len(self.prizes)) or not (0 <= target < len(self.prizes)):
            return False
        self.prizes[index], self.prizes[target] = self.prizes[target], self.prizes[index]
        return True

    # ------------------------------------------------------------------
    def add_prize(self, input_func=input) -> bool:
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
            return False

        existing = {p["name"] for p in self.prizes}
        while True:
            name = input_func("奖项名称（需唯一）：").strip()
            if not name:
                print("奖项名称不能为空。")
            elif name in existing:
                print("该奖项名称已存在，请重新输入。")
            else:
                break

        while True:
            raw = input_func("奖项数量（正整数）：").strip()
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("数量必须为正整数。")

        print("权重规则：1. 均匀权重  2. 积分权重（与积分成反比）  3. 工龄权重（与工龄成正比）")
        while True:
            choice = input_func("请选择权重规则 (1/2/3)：").strip()
            if choice in self.RULE_CHOICES:
                weight_rule = self.RULE_CHOICES[choice]
                break
            print("无效选择。")

        while True:
            answer = input_func("是否允许重复中奖？(y/n)：").strip().lower()
            if answer in ("y", "n"):
                allow_duplicate = answer == "y"
                break
            print("请输入 y 或 n。")

        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )
        return True

    def configure(self, input_func=input) -> bool:
        """Interactively configure prizes. Returns True if the user confirms."""
        self.prizes = []
        print("\n=== 抽奖规则配置 / Lottery Rule Configuration ===")

        while len(self.prizes) < self.MAX_PRIZES:
            answer = input_func(
                f"是否添加奖项（当前 {len(self.prizes)} 个，最多 {self.MAX_PRIZES} 个）？(y/n)："
            ).strip().lower()
            if answer != "y":
                break
            self.add_prize(input_func)

        if not self.prizes:
            print("未配置任何奖项。")
            return False

        if input_func("是否调整奖项顺序？(y/n)：").strip().lower() == "y":
            self._adjust_order(input_func)

        print(self.summary_text())
        answer = input_func("确认以上规则并开始抽奖？(y/n)：").strip().lower()
        return answer == "y"

    def _adjust_order(self, input_func=input) -> None:
        while True:
            for idx, prize in enumerate(self.prizes, 1):
                print(f"  {idx}. {prize['name']}")
            raw = input_func("输入 '序号 u'（上移）或 '序号 d'（下移），回车结束：").strip()
            if not raw:
                break
            parts = raw.split()
            if len(parts) != 2 or not parts[0].isdigit() or parts[1].lower() not in ("u", "d"):
                print("格式错误，请重新输入。")
                continue
            index = int(parts[0]) - 1
            if not self.move_prize(index, up=parts[1].lower() == "u"):
                print("无法移动该奖项。")
