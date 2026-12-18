"""Lottery rule configuration: prizes, summary, ordering and confirmation."""

from utils.formatter import format_table


class RuleConfigurator:
    """Interactively configures prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def configure(self):
        """Run the configuration dialogue.

        Returns a list of prize dicts (keys: name, quantity, weight_rule,
        allow_duplicate) once the user confirms, otherwise None.
        """
        print("\n===== Lottery Rule Configuration =====")
        print("Weighting rules:")
        print("  Uniform weighting : every employee has an equal chance.")
        print("  Points-based      : probability proportional to participation points.")
        print("  Tenure-based      : probability proportional to length of employment.")
        print("  Individual weight = individual metric value / total metric value.")

        prizes = []
        while True:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= self.MAX_PRIZES:
                print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        self.print_summary(prizes)
        if self._ask_yes_no("Adjust prize order? (y/n): "):
            prizes = self._reorder(prizes)
            self.print_summary(prizes)

        if self._ask_yes_no("Confirm and start the draw? (y/n): "):
            return prizes
        print("Draw cancelled. Rules discarded.")
        return None

    def print_summary(self, prizes):
        print("\n----- Rule Summary -----")
        rows = [
            (
                index,
                prize["name"],
                prize["quantity"],
                self.WEIGHT_LABELS[prize["weight_rule"]],
                "Yes" if prize["allow_duplicate"] else "No",
            )
            for index, prize in enumerate(prizes, start=1)
        ]
        print(format_table(["Order", "Prize", "Items", "Weighting", "Repeat allowed"], rows))
        print(f"Total number of prizes: {len(prizes)}")
        if self.has_duplicate_risk(prizes):
            print(
                "提醒：存在重复中奖风险。已设置允许重复中奖的奖项，同一员工可能在多个奖项中中奖。"
            )
        print("------------------------")

    @staticmethod
    def has_duplicate_risk(prizes):
        return len(prizes) > 1 and any(prize["allow_duplicate"] for prize in prizes)

    def _ask_prize(self, existing):
        print(f"\n--- Prize {len(existing) + 1} ---")
        used_names = {prize["name"] for prize in existing}
        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if name in used_names:
                print("Prize name must be unique.")
                continue
            break

        quantity = self._ask_positive_int("Number of items: ")

        print("Weight rule:")
        for key, rule in self.WEIGHT_OPTIONS.items():
            print(f"  {key}. {self.WEIGHT_LABELS[rule]}")
        while True:
            choice = input("Select weight rule (1-3): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                weight_rule = self.WEIGHT_OPTIONS[choice]
                break
            print("Invalid choice. Please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _reorder(self, prizes):
        ordering = list(prizes)
        while True:
            print("\nCurrent prize order:")
            for index, prize in enumerate(ordering, start=1):
                print(f"  {index}. {prize['name']}")
            raw = input("Enter 'FROM TO' to move a prize, or 'done': ").strip().lower()
            if raw in ("", "done", "d"):
                return ordering
            parts = raw.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Invalid input. Example: 2 1")
                continue
            source, target = int(parts[0]), int(parts[1])
            size = len(ordering)
            if not (1 <= source <= size and 1 <= target <= size):
                print(f"Positions must be between 1 and {size}.")
                continue
            item = ordering.pop(source - 1)
            ordering.insert(target - 1, item)

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    @staticmethod
    def _ask_positive_int(prompt):
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value
