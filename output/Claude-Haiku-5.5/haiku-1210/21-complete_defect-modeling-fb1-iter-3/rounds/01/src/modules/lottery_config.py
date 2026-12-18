"""Lottery rule configuration: prizes, weighting rules, risk check and confirmation."""

from utils.console import ask, ask_yes_no

MAX_PRIZES = 5

WEIGHT_RULE_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_RULE_TEXT = {
    "equal": "Uniform weighting (every employee has an equal chance)",
    "score": "Points-based weighting (probability proportional to participation points)",
    "tenure": "Tenure-based weighting (probability proportional to length of employment)",
}

WEIGHT_RULE_SHORT = {"equal": "Uniform", "score": "Points", "tenure": "Tenure"}


class LotteryConfigurator:
    """Holds the prize configuration and provides an interactive configuration flow."""

    def __init__(self):
        self.prizes: list = []
        self.confirmed = False

    def add_prize(self, name, quantity, weight_rule: str, allow_duplicate: bool) -> dict:
        """Add a prize after validation. Returns a copy of the stored prize."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_TEXT:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self.prizes.append(prize)
        self.confirmed = False
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        """Remove prize at zero-based index and return it."""
        self._check_index(index)
        self.confirmed = False
        return self.prizes.pop(index)

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize to a new position in the draw order (zero-based indexes)."""
        self._check_index(from_index)
        self._check_index(to_index)
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)
        self.confirmed = False

    def has_repeat_winner_risk(self) -> bool:
        """True if a prize allowing repeats is followed by another prize (same person may win twice)."""
        last = len(self.prizes) - 1
        return any(p["allow_duplicate"] for i, p in enumerate(self.prizes) if i < last)

    def summary_text(self) -> str:
        """Rule summary: prize list, total number of prizes and repeat-winner risk."""
        if not self.prizes:
            return "No prizes configured."
        lines = ["Prize list (in draw order):"]
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_RULE_SHORT[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_winner_risk():
            lines.append(
                "WARNING: Repeated winners are possible. Some prizes allow repeat wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("Repeated winners: no risk detected.")
        return "\n".join(lines)

    def configure(self):
        """Interactive configuration. Returns confirmed prize list, or None if cancelled."""
        while True:
            print()
            print(self.summary_text())
            print()
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("4. Confirm rules and start draw")
            print("0. Cancel and return to main menu")
            choice = ask("Select an option: ")

            if choice == "1":
                self._prompt_add()
            elif choice == "2":
                self._prompt_remove()
            elif choice == "3":
                self._prompt_move()
            elif choice == "4":
                if not self.prizes:
                    print("Please add at least one prize before starting the draw.")
                    continue
                if self.has_repeat_winner_risk():
                    print("Reminder: repeated winners are possible under the current rules.")
                if ask_yes_no("Confirm the rules and start the draw?"):
                    self.confirmed = True
                    return [dict(p) for p in self.prizes]
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    def _prompt_add(self) -> None:
        if len(self.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = ask("Prize name (must be unique): ")
        quantity_text = ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weight rule:")
        for key, rule in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {WEIGHT_RULE_TEXT[rule]}")
        rule_choice = ask("Select weight rule (1-3): ")
        if rule_choice not in WEIGHT_RULE_OPTIONS:
            print("Invalid weight rule.")
            return
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.add_prize(name, quantity, WEIGHT_RULE_OPTIONS[rule_choice], allow_duplicate)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _prompt_remove(self) -> None:
        if not self.prizes:
            print("No prizes to remove.")
            return
        position = self._ask_position("Enter the prize number to remove: ")
        if position is None:
            return
        removed = self.remove_prize(position)
        print(f"Prize '{removed['name']}' removed.")

    def _prompt_move(self) -> None:
        if len(self.prizes) < 2:
            print("At least two prizes are required to adjust the order.")
            return
        source = self._ask_position("Enter the prize number to move: ")
        if source is None:
            return
        target = self._ask_position("Enter the new position: ")
        if target is None:
            return
        self.move_prize(source, target)
        print("Prize order updated.")

    def _ask_position(self, prompt: str):
        text = ask(prompt)
        try:
            number = int(text)
        except ValueError:
            print("Please enter a valid number.")
            return None
        if not 1 <= number <= len(self.prizes):
            print("Number out of range.")
            return None
        return number - 1

    def _check_index(self, index: int) -> None:
        if not isinstance(index, int) or not 0 <= index < len(self.prizes):
            raise ValueError("Prize index out of range.")
