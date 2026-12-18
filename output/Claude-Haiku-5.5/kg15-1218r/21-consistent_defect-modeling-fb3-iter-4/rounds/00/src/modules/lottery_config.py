"""Lottery rule configuration: prizes, weighting rules, repeat-win settings and confirmation."""

from datetime import datetime

from utils.console import ask_yes_no


WEIGHT_LABELS = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability inversely proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}
WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryConfigurator:
    """Collects and validates up to 5 prizes, then asks the user to confirm."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []
        self.confirmed = False
        self.configured_at = None

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Validate and add a prize. Raises ValueError on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("奖项名称不能为空。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError("奖项名称必须唯一，该名称已存在。")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能配置 {self.MAX_PRIZES} 个奖项。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("权重规则无效，必须为 equal / score / tenure。")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self.prizes.append(prize)
        return prize

    def remove_prize(self, index):
        """Remove the prize at 0-based index."""
        if index < 0 or index >= len(self.prizes):
            raise ValueError("奖项序号无效。")
        return self.prizes.pop(index)

    def reorder(self, order):
        """Reorder prizes. order is a list of 1-based indexes forming a permutation."""
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            raise ValueError("排序无效，请输入所有奖项序号的一个完整排列。")
        self.prizes = [self.prizes[i - 1] for i in order]

    def total_items(self):
        return sum(prize["quantity"] for prize in self.prizes)

    def has_repeat_winner_risk(self):
        """Risk exists when a later prize allows repeated winners of earlier prizes."""
        return any(prize["allow_duplicate"] for prize in self.prizes[1:])

    def summary_text(self):
        lines = ["", "=== Lottery Rule Summary ==="]
        for idx, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {idx}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        lines.append(f"Total number of items: {self.total_items()}")
        return "\n".join(lines)

    def configure_interactively(self, input_func=input):
        """Run the interactive configuration. Returns True if the user confirmed the rules."""
        print("\n=== Lottery Rule Configuration ===")
        while True:
            self._print_prizes()
            print("Commands: [a] add prize  [d] delete prize  [r] reorder prizes  "
                  "[f] finish  [q] cancel")
            command = input_func("Select command: ").strip().lower()
            if command == "a":
                self._add_interactive(input_func)
            elif command == "d":
                self._delete_interactive(input_func)
            elif command == "r":
                self._reorder_interactive(input_func)
            elif command == "f":
                if not self.prizes:
                    print("At least one prize must be configured.")
                    continue
                print(self.summary_text())
                if self.has_repeat_winner_risk():
                    print("WARNING: Repeated winners are possible. An employee who won an earlier "
                          "prize may win a later prize that allows repeat wins.")
                if ask_yes_no("Confirm these rules and enter the draw process? (y/n): ", input_func):
                    self.confirmed = True
                    self.configured_at = datetime.now()
                    return True
            elif command == "q":
                return False
            else:
                print("Unknown command.")

    def _print_prizes(self):
        if not self.prizes:
            print("(no prizes configured)")
            return
        print("Current prize order:")
        for idx, prize in enumerate(self.prizes, start=1):
            print(f"  {idx}. {prize['name']} x{prize['quantity']} "
                  f"[{prize['weight_rule']}] repeat={'yes' if prize['allow_duplicate'] else 'no'}")

    def _add_interactive(self, input_func):
        if len(self.prizes) >= self.MAX_PRIZES:
            print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
            return
        name = input_func("Prize name (must be unique): ").strip()
        quantity_text = input_func("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weighting rule:")
        print("  1. Uniform weighting")
        print("  2. Points-based weighting")
        print("  3. Tenure-based weighting")
        choice = input_func("Select weighting rule (1-3): ").strip()
        if choice not in WEIGHT_CHOICES:
            print("Invalid weighting rule.")
            return
        repeat = input_func("Allow repeated wins for this prize? (y/n): ").strip().lower()
        if repeat not in ("y", "n", "yes", "no"):
            print("Please answer 'y' or 'n'.")
            return
        try:
            self.add_prize(name, quantity, WEIGHT_CHOICES[choice], repeat in ("y", "yes"))
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _delete_interactive(self, input_func):
        if not self.prizes:
            print("No prizes to delete.")
            return
        text = input_func("Enter prize number to delete: ").strip()
        try:
            removed = self.remove_prize(int(text) - 1)
            print(f"Deleted prize '{removed['name']}'.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_interactive(self, input_func):
        if len(self.prizes) < 2:
            print("At least two prizes are needed to reorder.")
            return
        text = input_func("Enter new order as numbers separated by commas (e.g. 2,1,3): ").strip()
        try:
            order = [int(part) for part in text.split(",") if part.strip()]
            self.reorder(order)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")
