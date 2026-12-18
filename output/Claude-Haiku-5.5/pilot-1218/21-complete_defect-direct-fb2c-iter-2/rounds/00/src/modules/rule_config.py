"""Lottery rule configuration: prizes, weighting rules and summaries."""

WEIGHT_RULES = ("equal", "score", "tenure")

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting (均等权重)",
    "score": "Points-based weighting (积分权重)",
    "tenure": "Tenure-based weighting (工龄权重)",
}


class RuleConfigurator:
    """Holds the prize configuration for a lottery."""

    MAX_PRIZES = 5

    def __init__(self):
        self._prizes = []

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize. Raises ValueError with a Chinese message on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError("奖项名称必须唯一，该名称已存在。")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置{self.MAX_PRIZES}个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("权重规则无效，请选择 equal / score / tenure。")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。")

        self._prizes.append(
            {
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            }
        )

    def remove_prize(self, index):
        """Remove the prize at zero-based index."""
        if not 0 <= index < len(self._prizes):
            raise ValueError("奖项序号无效。")
        return self._prizes.pop(index)

    def move_prize(self, from_index, to_index):
        """Move a prize from one zero-based position to another."""
        count = len(self._prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("奖项序号无效。")
        prize = self._prizes.pop(from_index)
        self._prizes.insert(to_index, prize)

    def clear(self):
        self._prizes = []

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def get_prizes(self):
        """Return copies of the prize dictionaries in draw order."""
        return [dict(prize) for prize in self._prizes]

    def prize_count(self):
        return len(self._prizes)

    def has_duplicate_risk(self):
        """True if a prize allowing repeated wins is followed by other prizes."""
        return any(prize["allow_duplicate"] for prize in self._prizes[:-1])

    def print_summary(self):
        """Print the prize list, total number of prizes and repeated-winner risk."""
        if not self._prizes:
            print("尚未配置任何奖项。")
            return
        print("\n========== Lottery Rule Summary ==========")
        for index, prize in enumerate(self._prizes, start=1):
            duplicate_text = "Yes" if prize["allow_duplicate"] else "No"
            print(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat winners allowed: {duplicate_text}"
            )
        print(f"Total number of prizes: {len(self._prizes)}")
        if self.has_duplicate_risk():
            print(
                "WARNING: Some prizes allow repeated winners. Winners of such prizes "
                "may win again in later prizes, which is a risk of repeated winners."
            )
        else:
            print("No risk of repeated winners detected.")
        print("==========================================\n")
