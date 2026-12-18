"""Interactive lottery rule configuration."""

from modules.models import MAX_PRIZES, WEIGHT_RULE_LABELS, WEIGHT_RULE_OPTIONS, Prize
from utils.console import prompt, prompt_int, prompt_yes_no, print_header


class RuleConfigurator:
    """Lets the user configure up to five prizes and confirm the draw rules."""

    def __init__(self):
        self.prizes: list[Prize] = []
        self.confirmed = False

    # --------------------------------------------------------------- main loop
    def run(self) -> list[Prize] | None:
        """Run the configuration dialog. Returns confirmed prizes, or None if cancelled."""
        self.prizes = []
        self.confirmed = False

        while True:
            print()
            print("Configured prizes:")
            self._print_prizes()
            print()
            print("  1. Add prize")
            print("  2. Delete prize")
            print("  3. Change prize order")
            print("  4. Review rule summary and confirm")
            print("  0. Cancel")
            choice = prompt("Select an option: ")

            if choice == "1":
                if len(self.prizes) >= MAX_PRIZES:
                    print(f"A maximum of {MAX_PRIZES} prizes can be configured.")
                else:
                    self._add_prize()
            elif choice == "2":
                self._delete_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                if not self.prizes:
                    print("Please add at least one prize before confirming.")
                    continue
                if self._review_and_confirm():
                    self.confirmed = True
                    return list(self.prizes)
            elif choice == "0":
                self.confirmed = False
                return None
            else:
                print("Invalid option. Please try again.")

    # ----------------------------------------------------------------- actions
    def _add_prize(self):
        print_header("Add Prize")
        name = self._ask_unique_name()
        quantity = prompt_int("Number of items (positive integer): ", minimum=1)

        print("Weight rules:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        rule = None
        while rule is None:
            rule = WEIGHT_RULE_OPTIONS.get(prompt("Choose weight rule [1-3]: "))
            if rule is None:
                print("Invalid choice. Please enter 1, 2 or 3.")

        allow_duplicate = prompt_yes_no("Allow repeated wins for this prize? (y/n): ")

        self.prizes.append(Prize(
            name=name,
            quantity=quantity,
            weight_rule=rule,
            allow_duplicate=allow_duplicate,
            draw_order=len(self.prizes) + 1,
        ))
        print(f"Prize '{name}' added.")

    def _ask_unique_name(self) -> str:
        while True:
            name = prompt("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p.name == name for p in self.prizes):
                print("A prize with this name already exists. Please choose a unique name.")
                continue
            return name

    def _delete_prize(self):
        if not self.prizes:
            print("No prizes to delete.")
            return
        self._print_prizes()
        position = prompt_int("Prize number to delete: ", 1, len(self.prizes))
        removed = self.prizes.pop(position - 1)
        self._renumber()
        print(f"Prize '{removed.name}' deleted.")

    def _reorder_prizes(self):
        if len(self.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self._print_prizes()
        source = prompt_int("Prize number to move: ", 1, len(self.prizes))
        target = prompt_int("New position: ", 1, len(self.prizes))
        prize = self.prizes.pop(source - 1)
        self.prizes.insert(target - 1, prize)
        self._renumber()
        print("Prize order updated.")

    def _renumber(self):
        for idx, prize in enumerate(self.prizes, start=1):
            prize.draw_order = idx

    # ----------------------------------------------------------------- summary
    def _print_prizes(self):
        if not self.prizes:
            print("  (no prizes configured)")
            return
        for prize in self.prizes:
            repeat = "Yes" if prize.allow_duplicate else "No"
            print(f"  {prize.draw_order}. {prize.name} | Items: {prize.quantity} | "
                  f"Weight: {WEIGHT_RULE_LABELS[prize.weight_rule]} | Repeat wins: {repeat}")

    @staticmethod
    def has_repeat_win_risk(prizes: list[Prize]) -> bool:
        """A risk exists when a prize allowing repeats is followed by at least one more prize."""
        return any(prize.allow_duplicate for prize in prizes[:-1])

    def _review_and_confirm(self) -> bool:
        print_header("Rule Summary")
        self._print_prizes()
        print(f"Total number of prizes: {len(self.prizes)}")
        if self.has_repeat_win_risk(self.prizes):
            print("WARNING: There is a risk of repeated winners. A person who wins a prize "
                  "allowing repeats may win a later prize.")
        else:
            print("No repeated-winner risk detected.")
        return prompt_yes_no("Confirm the rules and start the draw? (y/n): ")
