"""Interactive lottery rule configuration."""

MAX_PRIZES = 5
WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}
_RESTART = object()


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._output = output_func

    def configure(self, total_employees):
        """Run the configuration flow.

        Returns a list of prize dicts once the user confirms, or None if cancelled.
        """
        while True:
            prizes = self._collect_prizes()
            if not prizes:
                return None
            result = self._review(prizes, total_employees)
            if result is _RESTART:
                continue
            return result

    def _collect_prizes(self):
        prizes = []
        self._output(f"\n=== 奖项配置（最多 {MAX_PRIZES} 个） ===")
        while len(prizes) < MAX_PRIZES:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= MAX_PRIZES:
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break
        return prizes

    def _review(self, prizes, total_employees):
        while True:
            self._print_summary(prizes, total_employees)
            choice = self._ask(
                "请选择：[y]确认开始抽奖 [o]调整奖项顺序 [a]添加奖项 "
                "[r]重新配置 [q]取消返回: "
            ).strip().lower()
            if choice == "y":
                return list(prizes)
            if choice == "o":
                self._reorder(prizes)
            elif choice == "a":
                if len(prizes) < MAX_PRIZES:
                    prizes.append(self._ask_prize(prizes))
                else:
                    self._output("已达到奖项数量上限。")
            elif choice == "r":
                return _RESTART
            elif choice == "q":
                return None
            else:
                self._output("无效选择，请重新输入。")

    def _ask_prize(self, existing):
        while True:
            name = self._ask("奖项名称: ").strip()
            if not name:
                self._output("奖项名称不能为空。")
                continue
            if any(p["name"] == name for p in existing):
                self._output("奖项名称已存在，请使用唯一的名称。")
                continue
            break

        while True:
            text = self._ask("奖项数量（正整数）: ").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            self._output("请输入正整数。")

        self._output("权重计算规则：")
        self._output("  1. 均匀加权（每人概率相等）")
        self._output("  2. 积分加权（概率与参与积分成正比）")
        self._output("  3. 工龄加权（概率与工龄成正比）")
        while True:
            choice = self._ask("请选择权重规则 (1/2/3): ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice]
                break
            self._output("无效选择，请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n): ")

        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        self._output("当前顺序：")
        for index, prize in enumerate(prizes, start=1):
            self._output(f"  {index}. {prize['name']}")
        while True:
            text = self._ask("请输入新的顺序（例如 2,1,3）: ").strip()
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._output("格式不正确，请输入逗号分隔的序号。")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._output("序号必须包含全部奖项且不重复。")
                continue
            reordered = [prizes[i - 1] for i in order]
            prizes[:] = reordered
            self._output("奖项顺序已调整。")
            return

    def _print_summary(self, prizes, total_employees):
        self._output("\n=== 规则摘要 ===")
        for index, prize in enumerate(prizes, start=1):
            dup_text = "Yes" if prize["allow_duplicate"] else "No"
            self._output(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | repeat allowed: {dup_text}"
            )
        total_quantity = sum(p["quantity"] for p in prizes)
        self._output(f"Total number of prizes: {len(prizes)}")
        self._output(f"Total number of winning slots: {total_quantity}")

        risks = []
        if any(p["allow_duplicate"] for p in prizes[1:]):
            risks.append("存在重复中奖风险：部分奖项允许已中奖员工再次中奖。")
        if total_quantity > total_employees:
            risks.append("奖项总人数超过员工总数，部分奖项可能无法完成抽取。")
        if risks:
            for risk in risks:
                self._output(f"警告：{risk}")
        else:
            self._output("No repeated-winner risk detected.")

    def _ask(self, prompt):
        return self._input(prompt)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            self._output("请输入 y 或 n。")
