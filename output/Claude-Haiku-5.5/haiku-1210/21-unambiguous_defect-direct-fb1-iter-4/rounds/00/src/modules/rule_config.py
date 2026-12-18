"""Lottery rule configuration: prizes, weighting rules and draw order."""

from typing import Callable

MAX_PRIZES = 5
WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}
WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Configures prizes and their draw rules."""

    def __init__(self, input_func: Callable[[str], str] = input):
        self._input = input_func
        self._prizes: list[dict] = []

    # ------------------------------------------------------------- data access
    def get_prizes(self) -> list[dict]:
        """Return a copy of the configured prizes in draw order."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name: str, quantity: int, weight_rule: str, allow_duplicate: bool) -> dict:
        """Add a prize after validation. Raises ValueError on invalid input."""
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")

        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }
        self._prizes.append(prize)
        return dict(prize)

    def remove_prize(self, index: int) -> dict:
        """Remove a prize by 0-based index."""
        if index < 0 or index >= len(self._prizes):
            raise ValueError("Invalid prize number.")
        return self._prizes.pop(index)

    def move_prize(self, source: int, target: int) -> None:
        """Move a prize from source index to target index (0-based)."""
        if not (0 <= source < len(self._prizes)) or not (0 <= target < len(self._prizes)):
            raise ValueError("Invalid prize number.")
        prize = self._prizes.pop(source)
        self._prizes.insert(target, prize)

    def has_repeat_risk(self) -> bool:
        """Repeated winners are possible when a prize allowing repeats is followed by other prizes."""
        return any(p["allow_duplicate"] for p in self._prizes[:-1])

    # ---------------------------------------------------------------- summary
    def rule_summary(self) -> str:
        lines = ["", "RULE SUMMARY", "-" * 60]
        if not self._prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self._prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append(
                "WARNING: Repeated winners are possible. A prize that allows repeat wins "
                "is drawn before other prizes, so its winners may win again later."
            )
        else:
            lines.append("Repeated-winner risk: none.")
        return "\n".join(lines)

    # ------------------------------------------------------------ interactive
    def interactive_configure(self, total_employees: int) -> list[dict]:
        """Interactive configuration loop. Returns prizes in draw order when finished."""
        while True:
            print(self.rule_summary())
            print("Commands: [a] add prize  [r] remove prize  [m] move prize  [d] done")
            command = self._ask("Command: ").lower()
            if command == "a":
                self._interactive_add(total_employees)
            elif command == "r":
                self._interactive_remove()
            elif command == "m":
                self._interactive_move()
            elif command == "d":
                if not self._prizes:
                    print("At least one prize is required.")
                    continue
                return self.get_prizes()
            else:
                print("Unknown command.")

    def confirm(self) -> bool:
        """Ask the user to confirm the rules before the draw."""
        answer = self._ask("Confirm the rules and start the draw? (y/n): ").lower()
        return answer in ("y", "yes")

    def _interactive_add(self, total_employees: int) -> None:
        if len(self._prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = self._ask("Prize name: ")
        try:
            quantity = int(self._ask("Number of items: "))
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        if quantity <= 0:
            print("Number of items must be a positive integer.")
            return
        if quantity > total_employees:
            print(f"Number of items ({quantity}) exceeds total employees ({total_employees}).")
            return

        print("Weight rules:")
        print("  1 - Uniform weighting (every employee has an equal chance)")
        print("  2 - Points-based weighting (probability proportional to participation points)")
        print("  3 - Tenure-based weighting (probability proportional to length of employment)")
        choice = self._ask("Select weight rule (1/2/3): ")
        if choice not in WEIGHT_RULE_CHOICES:
            print("Invalid weight rule selection.")
            return

        duplicate_answer = self._ask("Allow repeated wins for this prize? (y/n): ").lower()
        if duplicate_answer not in ("y", "n", "yes", "no"):
            print("Please answer y or n.")
            return

        try:
            self.add_prize(
                name,
                quantity,
                WEIGHT_RULE_CHOICES[choice],
                duplicate_answer in ("y", "yes"),
            )
        except ValueError as exc:
            print(f"Error: {exc}")
        else:
            print("Prize added.")

    def _interactive_remove(self) -> None:
        index = self._ask_index("Prize number to remove: ")
        if index is None:
            return
        try:
            removed = self.remove_prize(index)
        except ValueError as exc:
            print(f"Error: {exc}")
        else:
            print(f"Removed prize: {removed['name']}")

    def _interactive_move(self) -> None:
        source = self._ask_index("Prize number to move: ")
        if source is None:
            return
        target = self._ask_index("Move to position: ")
        if target is None:
            return
        try:
            self.move_prize(source, target)
        except ValueError as exc:
            print(f"Error: {exc}")
        else:
            print("Prize order updated.")

    def _ask_index(self, prompt: str) -> int | None:
        text = self._ask(prompt)
        try:
            return int(text) - 1
        except ValueError:
            print("Please enter a valid prize number.")
            return None

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()
