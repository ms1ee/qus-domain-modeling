"""Interactive lottery rule configuration."""


class LotteryConfigurator:
    """Collects prize definitions from the user and shows a rule summary."""

    MAX_PRIZES = 5
    RULE_OPTIONS = {
        "1": ("equal", "Uniform weighting"),
        "2": ("score", "Points-based weighting"),
        "3": ("tenure", "Tenure-based weighting"),
    }

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    # ----- public --------------------------------------------------------
    def configure(self):
        """Run the configuration dialog. Returns the prize list, or None if not confirmed."""
        self._print("\n==== Lottery Rule Configuration ====")
        self._print("Weighting rules:")
        self._print("  1) Uniform weighting: every employee has an equal chance.")
        self._print("  2) Points-based weighting: probability proportional to participation points.")
        self._print("  3) Tenure-based weighting: probability proportional to length of employment.")
        self._print("  Individual weight = individual metric value / total metric value.")

        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            prizes.append(self._ask_prize(len(prizes) + 1, prizes))
            if len(prizes) >= self.MAX_PRIZES:
                self._print(f"Maximum of {self.MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize?"):
                break

        prizes = self._adjust_order(prizes)
        summary = self.build_summary(prizes)
        self._print_summary(prizes, summary)

        if not self._ask_yes_no("Confirm the rules and start the draw?"):
            return None
        return prizes

    @staticmethod
    def build_summary(prizes):
        """Return total prizes count and whether a repeated-winner risk exists."""
        risk = any(prize["allow_duplicate"] for prize in prizes[:-1])
        return {"totalPrizes": len(prizes), "repeatWinRiskWarning": risk}

    # ----- internals -----------------------------------------------------
    def _ask_prize(self, number, existing):
        self._print(f"\n-- Prize {number} --")
        existing_names = {prize["name"] for prize in existing}
        while True:
            name = self._input("Prize name: ").strip()
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if name in existing_names:
                self._print("Prize name must be unique.")
                continue
            break

        while True:
            text = self._input("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            self._print("Please enter a positive integer.")

        self._print("Weight calculation rule:")
        for key, (_, label) in self.RULE_OPTIONS.items():
            self._print(f"  {key}) {label}")
        while True:
            choice = self._input("Select rule (1-3): ").strip()
            if choice in self.RULE_OPTIONS:
                rule = self.RULE_OPTIONS[choice][0]
                break
            self._print("Invalid choice.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize?")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": rule,
            "allow_duplicate": allow_duplicate,
        }

    def _adjust_order(self, prizes):
        if len(prizes) < 2:
            return prizes
        while True:
            self._print("\nCurrent draw order:")
            self._print_prize_list(prizes)
            text = self._input("Enter new order as numbers (e.g. 2,1,3), or press Enter to keep: ").strip()
            if not text:
                return prizes
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                self._print("Invalid input, please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, len(prizes) + 1)):
                self._print(f"Order must contain each number 1-{len(prizes)} exactly once.")
                continue
            return [prizes[index - 1] for index in order]

    def _print_prize_list(self, prizes):
        for index, prize in enumerate(prizes, start=1):
            self._print(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"rule: {self._rule_label(prize['weight_rule'])} | "
                f"repeat wins: {'yes' if prize['allow_duplicate'] else 'no'}"
            )

    def _print_summary(self, prizes, summary):
        self._print("\n==== Rule Summary ====")
        self._print_prize_list(prizes)
        self._print(f"Total number of prizes: {summary['totalPrizes']}")
        if summary["repeatWinRiskWarning"]:
            self._print(
                "WARNING: Repeated winners are possible. A prize allowing repeat wins may be won "
                "by an employee who also wins a later prize."
            )
        else:
            self._print("No repeated-winner risk detected.")

    def _ask_yes_no(self, question):
        while True:
            answer = self._input(f"{question} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._print("Please answer y or n.")

    @classmethod
    def _rule_label(cls, rule):
        for _, (key, label) in cls.RULE_OPTIONS.items():
            if key == rule:
                return label
        return rule
