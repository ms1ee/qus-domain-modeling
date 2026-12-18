"""Interactive lottery rule (prize) configuration."""

from modules.employee_manager import EmployeeManager


MAX_PRIZES = 5
WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_LABELS = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to points)",
    "tenure": "Tenure-based weighting (probability proportional to tenure)",
}
WEIGHT_SHORT_LABELS = {
    "equal": "Uniform",
    "score": "Points",
    "tenure": "Tenure",
}


class RuleConfig:
    """Stores prize configuration and guides the user through it."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the configured prizes."""
        return [dict(prize) for prize in self._prizes]

    def clear(self):
        self._prizes = []

    # ------------------------------------------------------------------
    # Programmatic configuration
    # ------------------------------------------------------------------
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(prize["name"] == name for prize in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def move_prize(self, source, target):
        """Move the prize at index source to index target (0-based)."""
        count = len(self._prizes)
        if not (0 <= source < count and 0 <= target < count):
            raise ValueError("Invalid prize position.")
        prize = self._prizes.pop(source)
        self._prizes.insert(target, prize)

    # ------------------------------------------------------------------
    # Risk and summary
    # ------------------------------------------------------------------
    def has_duplicate_risk(self, headcount):
        """True if repeated winners are possible under the current rules."""
        if not self._prizes:
            return False
        if len(self._prizes) > 1 and any(prize["allow_duplicate"] for prize in self._prizes):
            return True
        total_quantity = sum(prize["quantity"] for prize in self._prizes)
        return total_quantity > headcount

    def build_summary(self, headcount):
        lines = ["", "=== Lottery Rule Summary ==="]
        if not self._prizes:
            lines.append("No prizes configured.")
            return "\n".join(lines)
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        lines.append(f"Eligible employees: {headcount}")
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_SHORT_LABELS[prize['weight_rule']]} | repeat wins: {repeat}"
            )
        if self.has_duplicate_risk(headcount):
            lines.append(
                "WARNING: There is a risk of repeated winners under the current rules "
                "(repeat wins allowed, or total items exceed headcount)."
            )
        else:
            lines.append("No risk of repeated winners detected.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Interactive configuration
    # ------------------------------------------------------------------
    def configure_interactively(self, headcount):
        """Guide the user through configuration. Returns True if confirmed for draw."""
        self.clear()
        print("\n=== Prize Configuration (maximum 5 prizes) ===")
        while True:
            self._prompt_new_prize()
            if len(self._prizes) >= MAX_PRIZES:
                print("Maximum number of prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?", default=False):
                break

        while True:
            print(self.build_summary(headcount))
            print("\n[1] Confirm and start draw")
            print("[2] Adjust prize order")
            print("[3] Reconfigure all prizes")
            print("[0] Cancel")
            choice = input("Select an option: ").strip()
            if choice == "1":
                return True
            if choice == "2":
                self._adjust_order()
            elif choice == "3":
                self.clear()
                print("\n=== Prize Configuration (maximum 5 prizes) ===")
                while True:
                    self._prompt_new_prize()
                    if len(self._prizes) >= MAX_PRIZES:
                        print("Maximum number of prizes reached.")
                        break
                    if not self._ask_yes_no("Add another prize?", default=False):
                        break
            elif choice == "0":
                return False
            else:
                print("Invalid option, please try again.")

    def _prompt_new_prize(self):
        while True:
            name = input("Prize name: ").strip()
            quantity_text = input("Number of items (positive integer): ").strip()
            try:
                quantity = int(quantity_text)
            except ValueError:
                print("Number of items must be a positive integer. Please re-enter this prize.")
                continue

            print("Weight rule:")
            print("  1. Uniform weighting")
            print("  2. Points-based weighting")
            print("  3. Tenure-based weighting")
            weight_choice = input("Select weight rule (1-3): ").strip()
            if weight_choice not in WEIGHT_OPTIONS:
                print("Invalid weight rule. Please re-enter this prize.")
                continue

            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?", default=False)
            try:
                self.add_prize(name, quantity, WEIGHT_OPTIONS[weight_choice], allow_duplicate)
                print(f"Prize '{name.strip()}' added.")
                return
            except ValueError as error:
                print(f"Error: {error} Please re-enter this prize.")

    def _adjust_order(self):
        if len(self._prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        print("Current prize order:")
        for index, prize in enumerate(self._prizes, start=1):
            print(f"  {index}. {prize['name']}")
        try:
            source = int(input("Enter the prize number to move: ").strip())
            target = int(input("Enter the new position: ").strip())
            self.move_prize(source - 1, target - 1)
            print("Prize order updated.")
        except ValueError as error:
            print(f"Invalid input: {error}")

    @staticmethod
    def _ask_yes_no(question, default=False):
        suffix = "[Y/n]" if default else "[y/N]"
        answer = input(f"{question} {suffix}: ").strip().lower()
        if not answer:
            return default
        return answer in ("y", "yes")
