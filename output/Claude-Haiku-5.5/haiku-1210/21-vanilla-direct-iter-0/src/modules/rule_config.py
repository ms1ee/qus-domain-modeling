"""Interactive lottery rule configuration."""

from typing import Callable, List, Dict, Optional

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = [
    ("equal", "Uniform weighting - every employee has an equal chance"),
    ("score", "Points-based weighting - probability proportional to participation points"),
    ("tenure", "Tenure-based weighting - probability proportional to length of employment"),
]

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Collects prize configuration from the user."""

    def __init__(self, input_func: Optional[Callable[[str], str]] = None):
        self._input = input_func or input

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            value = self._ask(prompt)
            try:
                number = int(value)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if number > 0:
                return number
            print("Please enter a positive integer.")

    def _ask_weight_rule(self) -> str:
        print("Weight rules:")
        for idx, (_, description) in enumerate(WEIGHT_RULE_OPTIONS, start=1):
            print(f"  {idx}. {description}")
        while True:
            choice = self._ask("Select weight rule (1-3): ")
            if choice in ("1", "2", "3"):
                return WEIGHT_RULE_OPTIONS[int(choice) - 1][0]
            print("Invalid choice, please enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            value = self._ask(prompt).lower()
            if value in ("y", "yes"):
                return True
            if value in ("n", "no"):
                return False
            print("Please enter y or n.")

    def confirm(self, prompt: str) -> bool:
        """Ask a yes/no question."""
        return self._ask_yes_no(prompt)

    def configure_prizes(self) -> List[Dict]:
        """Interactively configure up to 5 prizes."""
        prizes: List[Dict] = []
        names = set()
        print(f"\n=== Lottery Rule Configuration (max {MAX_PRIZES} prizes) ===")
        print("Enter an empty prize name to finish configuration.")
        while len(prizes) < MAX_PRIZES:
            name = self._ask(f"Prize {len(prizes) + 1} name: ")
            if not name:
                if prizes:
                    break
                print("At least one prize is required.")
                continue
            if name in names:
                print("Prize name must be unique.")
                continue
            quantity = self._ask_positive_int("Number of items: ")
            weight_rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
            prizes.append(
                {
                    "name": name,
                    "quantity": quantity,
                    "weight_rule": weight_rule,
                    "allow_duplicate": allow_duplicate,
                }
            )
            names.add(name)
        if len(prizes) == MAX_PRIZES:
            print("Maximum of 5 prizes reached.")
        return prizes

    @staticmethod
    def has_repeat_risk(prizes: List[Dict]) -> bool:
        """Repeated winners are possible when repeats are allowed and there are several prizes."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def show_summary(self, prizes: List[Dict], employee_count: Optional[int] = None) -> None:
        """Display the rule summary."""
        print("\n=== Rule Summary ===")
        for idx, prize in enumerate(prizes, start=1):
            repeat = "yes" if prize["allow_duplicate"] else "no"
            print(
                f"{idx}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weight: {WEIGHT_LABELS[prize['weight_rule']]} | Repeat allowed: {repeat}"
            )
        print(f"Total number of prizes: {len(prizes)}")
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of items: {total_items}")
        if employee_count is not None and total_items > employee_count:
            print("WARNING: Total number of items exceeds the number of employees; some prizes may not be drawn.")
        if self.has_repeat_risk(prizes):
            print("WARNING: Risk of repeated winners - some employees may win more than one prize.")

    def adjust_order(self, prizes: List[Dict]) -> List[Dict]:
        """Let the user change the prize drawing order."""
        ordered = list(prizes)
        while True:
            print("Current prize order:")
            for idx, prize in enumerate(ordered, start=1):
                print(f"  {idx}. {prize['name']}")
            command = self._ask("Enter 'u N' (move up), 'd N' (move down), or press Enter to finish: ").lower()
            if not command:
                return ordered
            parts = command.split()
            if len(parts) == 2 and parts[0] in ("u", "d") and parts[1].isdigit():
                position = int(parts[1]) - 1
                if 0 <= position < len(ordered):
                    target = position - 1 if parts[0] == "u" else position + 1
                    if 0 <= target < len(ordered):
                        ordered[position], ordered[target] = ordered[target], ordered[position]
                    else:
                        print("Cannot move the prize any further.")
                    continue
            print("Invalid command.")
