"""Lottery rule configuration: prizes, weighting rules and summaries."""

MAX_PRIZES = 5

WEIGHT_CHOICES = {
    "1": ("equal", "均匀权重（每位员工机会均等）"),
    "2": ("score", "积分权重（概率与参与积分成正比）"),
    "3": ("tenure", "工龄权重（概率与工龄月数成正比）"),
}

WEIGHT_LABELS = {
    "equal": "均匀权重",
    "score": "积分权重",
    "tenure": "工龄权重",
}


class RuleConfig:
    """Holds the configured prizes and their rules."""

    def __init__(self):
        self.prizes = []

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> None:
        """Validate and add a prize. Raises ValueError with a Chinese message on failure."""
        name = (name or "").strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"奖项名称 '{name}' 已存在，名称必须唯一。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure 之一。")
        self.prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": bool(allow_duplicate),
            }
        )

    def interactive_setup(self, input_func=input) -> None:
        """Interactively configure up to MAX_PRIZES prizes."""
        print(f"\n开始配置抽奖规则（最多 {MAX_PRIZES} 个奖项）")
        while len(self.prizes) < MAX_PRIZES:
            name = input_func("奖项名称: ")
            quantity_text = input_func("奖项数量（正整数）: ").strip()
            print("权重规则:")
            for key, (_, label) in WEIGHT_CHOICES.items():
                print(f"  {key}. {label}")
            choice = input_func("请选择权重规则 [1/2/3]: ").strip()
            dup_text = input_func("是否允许重复中奖? (y/n): ").strip().lower()

            try:
                quantity = int(quantity_text)
            except ValueError:
                print("错误：奖项数量必须为正整数，请重新配置该奖项。")
                continue
            if choice not in WEIGHT_CHOICES:
                print("错误：权重规则选择无效，请重新配置该奖项。")
                continue
            if dup_text not in ("y", "n", "yes", "no"):
                print("错误：请输入 y 或 n，请重新配置该奖项。")
                continue

            try:
                self.add_prize(
                    name,
                    quantity,
                    WEIGHT_CHOICES[choice][0],
                    dup_text in ("y", "yes"),
                )
                print(f"已添加奖项: {name.strip()}")
            except ValueError as exc:
                print(f"错误：{exc}")
                continue

            if len(self.prizes) >= MAX_PRIZES:
                print("已达到最大奖项数量。")
                break
            more = input_func("是否继续添加奖项? (y/n): ").strip().lower()
            if more not in ("y", "yes"):
                break

        if not self.prizes:
            print("未配置任何奖项。")

    def move_prize(self, src_index: int, dst_index: int) -> None:
        """Move a prize from src_index to dst_index (0-based)."""
        count = len(self.prizes)
        if not (0 <= src_index < count) or not (0 <= dst_index < count):
            raise ValueError("序号超出范围。")
        prize = self.prizes.pop(src_index)
        self.prizes.insert(dst_index, prize)

    def risky_duplicate_prizes(self) -> list:
        """Names of prizes that allow repeated winners."""
        return [p["name"] for p in self.prizes if p["allow_duplicate"]]

    def summary_text(self) -> str:
        """Rule summary including prize list, total and repeated-winner risk."""
        lines = ["========== 抽奖规则摘要 =========="]
        if not self.prizes:
            lines.append("尚未配置任何奖项。")
            return "\n".join(lines)

        for idx, p in enumerate(self.prizes, 1):
            dup = "允许" if p["allow_duplicate"] else "不允许"
            lines.append(
                f"  {idx}. {p['name']} | 数量 {p['quantity']} | "
                f"{WEIGHT_LABELS[p['weight_rule']]} | 重复中奖{dup}"
            )
        lines.append(f"奖项总数: {len(self.prizes)}")

        risky = self.risky_duplicate_prizes()
        if risky:
            lines.append(
                "【风险提示】以下奖项允许重复中奖，同一员工可能多次中奖: "
                + "、".join(risky)
            )
        else:
            lines.append("重复中奖风险: 无（所有奖项均不允许重复中奖）")
        lines.append("=================================")
        return "\n".join(lines)
