"""Lottery rule configuration: prizes, order adjustment, summary and confirmation."""


class RuleConfigurator:
    """Interactive configuration of lottery prizes."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {
        "1": ("equal", "Uniform weighting"),
        "2": ("score", "Points-based weighting"),
        "3": ("tenure", "Tenure-based weighting"),
    }

    # ------------------------------------------------------------- configure
    def configure(self) -> list:
        """Interactively collect up to 5 prizes."""
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        print("  1. Uniform weighting: every employee has an equal chance.")
        print("  2. Points-based weighting: probability proportional to participation points.")
        print("  3. Tenure-based weighting: probability proportional to length of employment.")
        print("  (individual weight = individual metric value / total metric value)")

        while len(prizes) < self.MAX_PRIZES:
            print(f"\n--- Prize {len(prizes) + 1} ---")
            name = self._ask_name(prizes)
            quantity = self._ask_positive_int("Number of items: ")
            rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no(
                "Allow repeated wins for this prize? (y/n): "
            )
            prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": rule,
                "allow_duplicate": allow_duplicate,
            })
            if len(prizes) >= self.MAX_PRIZES:
                print("Maximum of 5 prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break
        return prizes

    @staticmethod
    def _ask_name(existing: list) -> str:
        used = {p["name"] for p in existing}
        while True:
            name = input("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
            elif name in used:
                print("Prize name must be unique.")
            else:
                return name

    @staticmethod
    def _ask_positive_int(prompt: str) -> int:
        while True:
            text = input(prompt).strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value <= 0:
                print("Please enter a positive integer.")
                continue
            return value

    def _ask_weight_rule(self) -> str:
        while True:
            choice = input("Weight rule (1: uniform, 2: points, 3: tenure): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                return self.WEIGHT_OPTIONS[choice][0]
            print("Please enter 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    # ----------------------------------------------------------- order
    def adjust_order(self, prizes: list) -> list:
        """Let the user change the draw order of prizes."""
        while True:
            self.show_prize_list(prizes)
            choice = input(
                "Enter 'move FROM TO' to reorder, or press Enter to keep this order: "
            ).strip()
            if not choice:
                return prizes
            parts = choice.split()
            if (
                len(parts) != 3
                or parts[0].lower() != "move"
                or not parts[1].isdigit()
                or not parts[2].isdigit()
            ):
                print("Invalid input. Example: move 2 1")
                continue
            src = int(parts[1]) - 1
            dst = int(parts[2]) - 1
            if not (0 <= src < len(prizes)) or not (0 <= dst < len(prizes)):
                print("Invalid position.")
                continue
            item = prizes.pop(src)
            prizes.insert(dst, item)

    # ------------------------------------------------------------- summary
    def show_prize_list(self, prizes: list) -> None:
        print("\nPrize draw order:")
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {self._rule_label(prize['weight_rule'])} | "
                f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )

    def has_duplicate_risk(self, prizes: list) -> bool:
        """Repeated winners are possible when a prize allows repeats and there are several prizes."""
        return len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes)

    def summary(self, prizes: list) -> str:
        lines = ["", "=== Rule Summary ==="]
        for index, prize in enumerate(prizes, start=1):
            lines.append(
                f"{index}. {prize['name']}: {prize['quantity']} item(s), "
                f"{self._rule_label(prize['weight_rule'])}, "
                f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
        lines.append(f"Total number of prizes: {len(prizes)}")
        lines.append(f"Total number of items: {sum(p['quantity'] for p in prizes)}")
        if self.has_duplicate_risk(prizes):
            lines.append(
                "WARNING: Risk of repeated winners - a person may win more than one prize."
            )
        else:
            lines.append("No risk of repeated winners.")
        return "\n".join(lines)

    def confirm(self, prizes: list) -> bool:
        """Show the summary and ask the user to confirm the draw."""
        print(self.summary(prizes))
        return self._ask_yes_no("Confirm and start the draw? (y/n): ")

    def _rule_label(self, rule: str) -> str:
        for key, (value, label) in self.WEIGHT_OPTIONS.items():
            if value == rule:
                return label
        return rule
