"""Lottery rule configuration: prizes, weighting rules and confirmation."""
from __future__ import annotations

from modules.models import (
    MAX_PRIZES,
    WEIGHT_EQUAL,
    WEIGHT_RULE_LABELS,
    WEIGHT_RULES,
    WEIGHT_SCORE,
    WEIGHT_TENURE,
    Prize,
)


class LotteryRule:
    """Holds the configured prizes and the confirmation state."""

    def __init__(self) -> None:
        self.prizes: list[Prize] = []
        self.confirmed: bool = False

    @property
    def total_prizes(self) -> int:
        return len(self.prizes)

    @property
    def repeat_winner_risk(self) -> bool:
        """True when at least one prize allows repeated wins (repeated winners possible)."""
        return any(prize.allow_duplicate for prize in self.prizes)

    def add_prize(self, name: str, quantity: int, weight_rule: str,
                  allow_duplicate: bool) -> Prize:
        name = name.strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if len(self.prizes) >= MAX_PRIZES:
            raise ValueError(f"At most {MAX_PRIZES} prizes are allowed.")
        if any(prize.name == name for prize in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if weight_rule not in WEIGHT_RULES:
            raise ValueError("Unknown weight rule.")
        prize = Prize(name=name, quantity=quantity, weight_rule=weight_rule,
                      allow_duplicate=bool(allow_duplicate))
        self.prizes.append(prize)
        return prize

    def remove_prize(self, index: int) -> None:
        if not 0 <= index < len(self.prizes):
            raise ValueError("Invalid prize number.")
        del self.prizes[index]

    def move_prize(self, from_index: int, to_index: int) -> None:
        """Move a prize from one zero-based position to another (changes draw order)."""
        count = len(self.prizes)
        if not (0 <= from_index < count and 0 <= to_index < count):
            raise ValueError("Invalid prize position.")
        prize = self.prizes.pop(from_index)
        self.prizes.insert(to_index, prize)

    def confirm(self) -> None:
        if not self.prizes:
            raise ValueError("At least one prize must be configured.")
        self.confirmed = True

    def to_engine_prizes(self) -> list[dict]:
        """Prize dictionaries in draw order for LotteryEngine."""
        return [prize.to_engine_dict() for prize in self.prizes]

    def summary_text(self) -> str:
        lines = ["", "=== Lottery Rule Summary ==="]
        if not self.prizes:
            lines.append("No prizes configured.")
        for position, prize in enumerate(self.prizes, start=1):
            repeat = "Allowed" if prize.allow_duplicate else "Not allowed"
            lines.append(
                f"{position}. {prize.name} | quantity: {prize.quantity} | "
                f"weighting: {prize.weight_label} | repeat wins: {repeat}"
            )
        lines.append(f"Total prizes: {self.total_prizes}/{MAX_PRIZES}")
        if self.repeat_winner_risk:
            lines.append("WARNING: Repeated winners are possible under this configuration.")
        else:
            lines.append("No repeated winners: each employee can win at most one prize.")
        return "\n".join(lines)


class RuleConfigurator:
    """Interactive console configuration of the lottery rules."""

    WEIGHT_CHOICES = {"1": WEIGHT_EQUAL, "2": WEIGHT_SCORE, "3": WEIGHT_TENURE}

    def __init__(self, input_func=input) -> None:
        self._input = input_func

    def configure(self) -> LotteryRule | None:
        """Run the configuration loop. Returns the confirmed rule or None if cancelled."""
        rule = LotteryRule()
        self._print_weighting_explanation()
        while True:
            print(rule.summary_text())
            print("\n1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Confirm rules and start draw")
            print("0. Cancel")
            choice = self._input("Select an option: ").strip()
            if choice == "1":
                self._add_prize(rule)
            elif choice == "2":
                self._remove_prize(rule)
            elif choice == "3":
                self._change_order(rule)
            elif choice == "4":
                if not rule.prizes:
                    print("Please add at least one prize before starting the draw.")
                    continue
                if rule.repeat_winner_risk:
                    print("\nReminder: repeated winners are possible with the current settings.")
                if self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
                    rule.confirm()
                    return rule
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")

    def _print_weighting_explanation(self) -> None:
        print("\nWeighting rules:")
        print("  1. Uniform weighting: every employee has an equal chance.")
        print("  2. Points-based weighting: probability proportional to participation points.")
        print("  3. Tenure-based weighting: probability proportional to length of employment.")
        print("  (Individual weight = individual metric / total metric.)")

    def _add_prize(self, rule: LotteryRule) -> None:
        if rule.total_prizes >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = self._input("Prize name (must be unique): ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        if any(prize.name == name for prize in rule.prizes):
            print("A prize with this name already exists.")
            return
        quantity = self._ask_positive_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        for key, weight in self.WEIGHT_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[weight]}")
        weight_rule = None
        while weight_rule is None:
            choice = self._input("Select weight rule (1-3): ").strip()
            weight_rule = self.WEIGHT_CHOICES.get(choice)
            if weight_rule is None:
                print("Please enter 1, 2 or 3.")
        allow = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        try:
            rule.add_prize(name, quantity, weight_rule, allow)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name}' added.")

    def _remove_prize(self, rule: LotteryRule) -> None:
        if not rule.prizes:
            print("No prizes to remove.")
            return
        number = self._ask_positive_int("Prize number to remove: ")
        try:
            rule.remove_prize(number - 1)
            print("Prize removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _change_order(self, rule: LotteryRule) -> None:
        if len(rule.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        while True:
            raw = self._input("Enter current position and new position (e.g. 2 1): ").strip()
            parts = raw.split()
            if len(parts) == 2 and all(part.isdigit() for part in parts):
                source, target = int(parts[0]), int(parts[1])
                try:
                    rule.move_prize(source - 1, target - 1)
                    print("Prize order updated.")
                    return
                except ValueError as exc:
                    print(f"Error: {exc}")
                    return
            print("Invalid input, please enter two numbers separated by a space.")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._input(prompt).strip()
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            raw = self._input(prompt).strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            print("Please answer y or n.")
