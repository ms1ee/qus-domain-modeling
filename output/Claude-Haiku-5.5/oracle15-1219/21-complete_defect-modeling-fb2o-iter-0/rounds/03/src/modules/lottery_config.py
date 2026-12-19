"""Interactive lottery rule configuration."""

from utils.console import ask, ask_choice, ask_int, ask_yes_no

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

RULE_BY_KEY = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryConfigurator:
    def __init__(self):
        self.prizes = []
        self.user_confirmed = False

    # ------------------------------------------------------------ programmatic
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            raise ValueError("奖项名称不能为空。")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"最多只能配置 {MAX_PRIZES} 个奖项。")
        if any(prize["name"] == name for prize in self.prizes):
            raise ValueError(f"奖项名称 “{name}” 已存在。")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖项数量必须为正整数。")
        if weight_rule not in WEIGHT_RULE_OPTIONS:
            raise ValueError("权重规则无效。")

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def get_prizes(self):
        """Return prizes in draw order as dicts usable by LotteryEngine."""
        return [dict(prize) for prize in self.prizes]

    def has_repeat_winner_risk(self):
        """A repeated-winner risk exists when any prize allows repeated wins."""
        return any(prize["allow_duplicate"] for prize in self.prizes)

    # ------------------------------------------------------------ interactive
    def configure_interactively(self):
        print("Weighting rules:")
        for key, rule in RULE_BY_KEY.items():
            print(f"  {key}. {WEIGHT_RULE_OPTIONS[rule]}")
        print()

        while True:
            name = self._ask_unique_name()
            quantity = ask_int("Number of items for this prize: ", minimum=1)
            rule_key = ask_choice("Select weighting rule [1/2/3]: ", list(RULE_BY_KEY.keys()))
            allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
            self.add_prize(name, quantity, RULE_BY_KEY[rule_key], allow_duplicate)
            print(f"Prize '{name}' added. ({len(self.prizes)}/{MAX_PRIZES})")

            if len(self.prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not ask_yes_no("Add another prize?"):
                break

    def _ask_unique_name(self):
        while True:
            name = ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(prize["name"] == name for prize in self.prizes):
                print("This prize name already exists. Please choose another one.")
                continue
            return name

    def reorder_interactively(self):
        if len(self.prizes) < 2:
            return
        print("Current draw order:")
        self._print_order()
        if not ask_yes_no("Do you want to adjust the prize order?"):
            return

        while True:
            text = ask("Enter the new order as prize numbers separated by commas (e.g. 2,1,3): ")
            try:
                indices = [int(part.strip()) - 1 for part in text.split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(indices) != list(range(len(self.prizes))):
                print("Each prize number must appear exactly once.")
                continue
            self.prizes = [self.prizes[i] for i in indices]
            break

        print("New draw order:")
        self._print_order()

    def _print_order(self):
        for position, prize in enumerate(self.prizes, start=1):
            print(f"  {position}. {prize['name']}")

    # ---------------------------------------------------------------- summary
    def summary_text(self):
        lines = ["=== Lottery Rule Summary ==="]
        lines.append(f"Total prizes: {len(self.prizes)}")
        lines.append("Draw order:")
        for position, prize in enumerate(self.prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {position}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_OPTIONS[prize['weight_rule']]} | "
                f"repeat wins: {repeat_text}"
            )
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated-winner risk detected. Some prizes allow repeated wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("Repeated-winner risk: none. Winners are excluded from later prizes.")
        return "\n".join(lines)

    def confirm(self):
        self.user_confirmed = ask_yes_no("Confirm the configuration and start the draw?")
        return self.user_confirmed
