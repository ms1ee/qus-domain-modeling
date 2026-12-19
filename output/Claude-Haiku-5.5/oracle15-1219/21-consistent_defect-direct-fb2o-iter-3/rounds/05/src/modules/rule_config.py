"""Interactive lottery rule configuration."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "均匀加权(每人概率相同)",
    "score": "积分加权(积分越高概率越低，与积分成反比)",
    "tenure": "工龄加权(工龄越长概率越高，与工龄成正比)",
}


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def configure(self):
        """Return the confirmed list of prize dicts, or None if cancelled."""
        prizes = []
        self._print("\n---------- 奖项配置 ----------")
        while len(prizes) < MAX_PRIZES:
            prize = self._ask_prize(prizes)
            prizes.append(prize)
            if len(prizes) >= MAX_PRIZES:
                self._print(f"已达到最多 {MAX_PRIZES} 个奖项。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n，默认 n): ", default=False):
                break

        if not prizes:
            self._print("未配置任何奖项。")
            return None

        prizes = self._maybe_reorder(prizes)
        self.show_summary(prizes)

        if self._ask_yes_no("确认以上规则并开始抽奖？(y/n，默认 n): ", default=False):
            return prizes
        self._print("已取消抽奖。")
        return None

    @staticmethod
    def has_repeat_risk(prizes):
        """Repeated winners are possible only for prizes after the first one that allow duplicates."""
        return any(prize["allow_duplicate"] for prize in prizes[1:])

    def show_summary(self, prizes):
        self._print("\n---------- 抽奖规则摘要 ----------")
        for index, prize in enumerate(prizes, 1):
            dup_text = "允许重复中奖" if prize["allow_duplicate"] else "不允许重复中奖"
            self._print(
                f"{index}. {prize['name']} | 名额: {prize['quantity']} | "
                f"权重: {WEIGHT_LABELS[prize['weight_rule']]} | {dup_text}")
        total_quantity = sum(prize["quantity"] for prize in prizes)
        self._print(f"奖项总数: {len(prizes)}  奖品总名额: {total_quantity}")
        if self.has_repeat_risk(prizes):
            self._print("警告：存在重复中奖风险，部分奖项允许同一员工多次中奖。")
        else:
            self._print("重复中奖风险: 无")
        self._print("----------------------------------")

    # ------------------------------------------------------------------ #
    # Prompts
    # ------------------------------------------------------------------ #
    def _ask_prize(self, existing):
        name = self._ask_name(existing)
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no(
            "是否允许重复中奖？(y/n，默认 n): ", default=False)
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_name(self, existing):
        used = {prize["name"] for prize in existing}
        while True:
            name = self._input("奖项名称: ").strip()
            if not name:
                self._print("奖项名称不能为空。")
                continue
            if name in used:
                self._print(f"奖项名称 '{name}' 已存在，名称必须唯一。")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._input("奖项名额(正整数): ").strip()
            try:
                value = int(text)
            except ValueError:
                self._print("名额必须为正整数。")
                continue
            if value <= 0:
                self._print("名额必须为正整数。")
                continue
            return value

    def _ask_weight_rule(self):
        self._print("权重规则:")
        self._print("  1. 均匀加权")
        self._print("  2. 积分加权(与参与积分成反比)")
        self._print("  3. 工龄加权(与工龄成正比)")
        while True:
            choice = self._input("请选择权重规则 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[choice]
            self._print("无效选择，请输入 1、2 或 3。")

    def _ask_yes_no(self, prompt, default=False):
        while True:
            answer = self._input(prompt).strip().lower()
            if answer == "":
                return default
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._print("请输入 y 或 n。")

    def _maybe_reorder(self, prizes):
        if not self._ask_yes_no("是否调整奖项抽取顺序？(y/n，默认 n): ", default=False):
            return prizes
        while True:
            self._print("当前抽取顺序:")
            for index, prize in enumerate(prizes, 1):
                self._print(f"  {index}. {prize['name']}")
            text = self._input("请输入新的顺序编号(如 2 1 3，直接回车保持不变): ")
            if not text.strip():
                return prizes
            try:
                order = [int(part) for part in text.replace(",", " ").split()]
            except ValueError:
                self._print("顺序编号必须为整数。")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._print(f"顺序必须包含 1 到 {len(prizes)} 且各出现一次。")
                continue
            return [prizes[i - 1] for i in order]
