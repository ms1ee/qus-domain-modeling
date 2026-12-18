"""Lottery rule configuration: prizes, weight rules, order adjustment and confirmation."""

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

MAX_PRIZES = 5


class RuleConfig:
    """Holds and configures the prize list for a lottery."""

    MAX_PRIZES = MAX_PRIZES

    def __init__(self):
        self._prizes = []

    def get_prizes(self):
        """Return a copy of the prize list (each prize is a dict)."""
        return [dict(prize) for prize in self._prizes]

    def clear(self):
        self._prizes = []

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Add a prize after validation. Raises ValueError on invalid input."""
        clean_name = str(name).strip() if name is not None else ""
        if not clean_name:
            raise ValueError("奖项名称不能为空。Prize name must not be empty.")
        if len(self._prizes) >= self.MAX_PRIZES:
            raise ValueError(f"最多只能设置{self.MAX_PRIZES}个奖项。Maximum {self.MAX_PRIZES} prizes.")
        if any(p["name"].casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"奖项名称必须唯一：{clean_name}。Prize name must be unique.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("奖品数量必须为正整数。Quantity must be a positive integer.")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("权重规则无效。Invalid weight rule.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("是否允许重复中奖必须为布尔值。allow_duplicate must be boolean.")
        self._prizes.append({
            "name": clean_name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, source_index, target_index):
        """Move a prize from source_index to target_index (zero-based)."""
        if not (0 <= source_index < len(self._prizes)) or not (0 <= target_index < len(self._prizes)):
            raise ValueError("奖项序号超出范围。Prize index out of range.")
        prize = self._prizes.pop(source_index)
        self._prizes.insert(target_index, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible when more than one prize exists and any prize allows repeats."""
        return len(self._prizes) > 1 and any(p["allow_duplicate"] for p in self._prizes)

    def summary_text(self, employee_count=None):
        """Return the rule summary text."""
        lines = ["=" * 50, "Lottery Rule Summary", "=" * 50]
        for index, prize in enumerate(self._prizes, start=1):
            repeat_text = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"{index}. {prize['name']} | Quantity: {prize['quantity']} | "
                f"Weight: {WEIGHT_LABELS[prize['weight_rule']]} | Repeat allowed: {repeat_text}")
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if employee_count is not None:
            lines.append(f"Eligible employees in list: {employee_count}")
        if self.has_repeat_risk():
            lines.append("WARNING: Risk of repeated winners - some prizes allow repeated wins, "
                         "so the same employee may win more than one prize.")
        else:
            lines.append("No risk of repeated winners.")
        lines.append("=" * 50)
        return "\n".join(lines)

    def configure_interactively(self, employee_count=None):
        """
        Interactive configuration. Returns True if the user confirmed the rules
        and the draw should start, otherwise False.
        """
        self.clear()
        print("=" * 50)
        print("Lottery Rule Configuration")
        print("=" * 50)

        while len(self._prizes) < self.MAX_PRIZES:
            if self._prizes:
                answer = input("Add another prize? (y/n): ").strip().lower()
                if answer not in ("y", "yes"):
                    break
            try:
                self._input_prize()
            except ValueError as exc:
                print(f"Invalid input: {exc}")

        if not self._prizes:
            print("No prizes configured. Returning to main menu.")
            return False

        if self._prizes and len(self._prizes) > 1:
            if input("Adjust prize order? (y/n): ").strip().lower() in ("y", "yes"):
                self._adjust_order_interactively()

        print(self.summary_text(employee_count))
        confirmed = input("Confirm the rules and start the draw? (y/n): ").strip().lower()
        return confirmed in ("y", "yes")

    def _input_prize(self):
        name = input("Prize name: ").strip()
        quantity_text = input("Number of items (positive integer): ").strip()
        if not quantity_text.isdigit() or int(quantity_text) <= 0:
            raise ValueError("奖品数量必须为正整数。Quantity must be a positive integer.")
        print("Weight rule:")
        print("  1) Uniform weighting (every employee has an equal chance)")
        print("  2) Points-based weighting (probability proportional to participation points)")
        print("  3) Tenure-based weighting (probability proportional to length of employment)")
        choice = input("Select weight rule (1/2/3): ").strip()
        if choice not in WEIGHT_CHOICES:
            raise ValueError("权重规则必须为 1、2 或 3。Weight rule must be 1, 2 or 3.")
        repeat_answer = input("Allow repeated wins for this prize? (y/n): ").strip().lower()
        if repeat_answer not in ("y", "n", "yes", "no"):
            raise ValueError("请输入 y 或 n。Please enter y or n.")
        self.add_prize(name, int(quantity_text), WEIGHT_CHOICES[choice],
                       repeat_answer in ("y", "yes"))

    def _adjust_order_interactively(self):
        while True:
            print("Current prize order:")
            for index, prize in enumerate(self._prizes, start=1):
                print(f"  {index}. {prize['name']}")
            text = input("Enter 'from to' positions (e.g. 2 1), or press Enter to finish: ").strip()
            if not text:
                break
            parts = text.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Invalid format. Please enter two numbers.")
                continue
            try:
                self.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            except ValueError as exc:
                print(f"Invalid input: {exc}")
