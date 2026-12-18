"""Interactive lottery rule configuration."""

from typing import Dict, List, Optional


class RuleConfigurator:
    """Collects prize configuration from the user and confirms the draw."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {
        "1": ("equal", "统一加权（每人等概率）"),
        "2": ("score", "积分加权（积分越低，中奖概率越高，权重 = 1/积分）"),
        "3": ("tenure", "工龄加权（工龄越长，中奖概率越高，权重 = 工龄）"),
    }

    def configure(self) -> Optional[List[Dict]]:
        """Run the configuration dialog.

        Returns the list of prize dictionaries in draw order, or None if the
        user cancels.
        """
        prizes: List[Dict] = []
        print("\n--- 抽奖规则配置（最多 5 个奖项）---")
        while True:
            prizes.append(self._input_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print("已达到最大奖项数量（5个）。")
                break
            if not self._ask_yes_no("是否继续添加奖项？(y/n): "):
                break

        while True:
            self.show_summary(prizes)
            choice = input("请选择 1-确认并开始抽奖  2-调整奖项顺序  0-取消: ").strip()
            if choice == "1":
                return prizes
            if choice == "2":
                prizes = self.reorder_prizes(prizes)
            elif choice == "0":
                return None
            else:
                print("无效输入，请重新选择。")

    def _input_prize(self, existing: List[Dict]) -> Dict:
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = input(f"第 {len(existing) + 1} 个奖项名称: ").strip()
            if not name:
                print("奖项名称不能为空。")
            elif name in existing_names:
                print("奖项名称已存在，必须唯一。")
            else:
                break

        quantity = self._input_positive_int("奖项数量（正整数）: ")

        print("权重规则：")
        for key, (_, label) in self.RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = input("请选择权重规则 (1/2/3): ").strip()
            if choice in self.RULE_OPTIONS:
                break
            print("请输入 1、2 或 3。")

        allow_duplicate = self._ask_yes_no(
            "是否允许重复中奖（同一员工在本奖项中可被多次抽中）？(y/n): "
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": self.RULE_OPTIONS[choice][0],
            "allow_duplicate": allow_duplicate,
        }

    def show_summary(self, prizes: List[Dict]) -> None:
        """Print the rule summary and repeated-winner warning if applicable."""
        print("\n=== 抽奖规则摘要 ===")
        for index, prize in enumerate(prizes, start=1):
            rule_label = self._rule_label(prize["weight_rule"])
            duplicate = "允许" if prize["allow_duplicate"] else "不允许"
            print(
                f"  {index}. {prize['name']} | 数量 {prize['quantity']} | "
                f"权重 {rule_label} | 重复中奖 {duplicate}"
            )
        print(f"奖项总数：{len(prizes)}")

        if self.has_repeat_risk(prizes):
            print("【提示】存在重复中奖风险：")
            if len(prizes) > 1:
                print("  - 中奖者会留在候选池中，后续奖项可能再次抽中同一员工。")
            if any(prize["allow_duplicate"] for prize in prizes):
                print("  - 部分奖项允许重复中奖，同一员工可能在该奖项中多次中奖。")

    @staticmethod
    def has_repeat_risk(prizes: List[Dict]) -> bool:
        """Whether repeated winners are possible under this configuration."""
        return len(prizes) > 1 or any(prize["allow_duplicate"] for prize in prizes)

    def reorder_prizes(self, prizes: List[Dict]) -> List[Dict]:
        """Let the user change the draw order of prizes."""
        count = len(prizes)
        while True:
            raw = input(f"请输入新的抽奖顺序（1-{count} 的编号，用空格分隔）: ").split()
            try:
                order = [int(item) for item in raw]
            except ValueError:
                print("请输入数字编号。")
                continue
            if sorted(order) == list(range(1, count + 1)):
                return [prizes[i - 1] for i in order]
            print("顺序无效，每个编号必须恰好出现一次。")

    def _input_positive_int(self, prompt: str) -> int:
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
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def _rule_label(self, rule: str) -> str:
        for key, (value, label) in self.RULE_OPTIONS.items():
            if value == rule:
                return label.split("（")[0]
        return rule
