"""Lottery rule configuration: prizes, summary, and ordering."""

from typing import List


class RuleConfigurator:
    """Interactively configures prizes for a lottery."""

    MAX_PRIZES = 5
    WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}
    WEIGHT_LABELS = {
        "equal": "Uniform weighting",
        "score": "Points-based weighting",
        "tenure": "Tenure-based weighting",
    }

    def __init__(self) -> None:
        self.prizes: List[dict] = []

    def configure(self) -> List[dict]:
        """Collect up to MAX_PRIZES prizes from the user."""
        self.prizes = []
        print(f"Add prizes (maximum {self.MAX_PRIZES}). Leave the name empty to finish.")
        print("Weighting rules:")
        print("  1 - Uniform weighting: every employee has an equal chance.")
        print("  2 - Points-based weighting: probability proportional to participation points.")
        print("  3 - Tenure-based weighting: probability proportional to length of employment.")
        print("  Individual weight = individual metric value / total metric value.")

        while len(self.prizes) < self.MAX_PRIZES:
            name = input(f"Prize {len(self.prizes) + 1} name: ").strip()
            if not name:
                if self.prizes:
                    break
                print("At least one prize is required.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print("Prize name must be unique.")
                continue

            quantity = self._ask_positive_int("Number of items: ")
            weight_rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")

            self.prizes.append(
                {
                    "name": name,
                    "quantity": quantity,
                    "weight_rule": weight_rule,
                    "allow_duplicate": allow_duplicate,
                }
            )

        if len(self.prizes) >= self.MAX_PRIZES:
            print("Maximum number of prizes reached.")
        return list(self.prizes)

    def summarize(self, prizes: List[dict]) -> None:
        """Display the rule summary and repeated-winner risk."""
        print("\n" + "=" * 60)
        print("Lottery rule summary")
        print("=" * 60)
        for index, prize in enumerate(prizes, start=1):
            print(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {self.WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {'allowed' if prize['allow_duplicate'] else 'not allowed'}"
            )
        print(f"Total number of prizes: {len(prizes)}")

        risky = [p["name"] for p in prizes if p["allow_duplicate"]]
        if len(prizes) > 1 and risky:
            print(
                "WARNING: Risk of repeated winners. Prizes allowing repeated wins: "
                + ", ".join(risky)
                + ". The same employee may win more than one prize."
            )
        print("=" * 60)

    def reorder(self, prizes: List[dict]) -> List[dict]:
        """Let the user adjust the prize order. Returns the new ordering."""
        current = list(prizes)
        while True:
            print("Current prize order:")
            for index, prize in enumerate(current, start=1):
                print(f"  {index}. {prize['name']}")
            text = input(
                "Enter new order as comma-separated numbers (e.g. 2,1,3), "
                "or press Enter to keep: "
            ).strip()
            if not text:
                return current
            try:
                order = [int(part.strip()) for part in text.split(",")]
            except ValueError:
                print("Invalid input. Please enter numbers separated by commas.")
                continue
            if sorted(order) != list(range(1, len(current) + 1)):
                print(f"Order must contain each number from 1 to {len(current)} exactly once.")
                continue
            current = [current[i - 1] for i in order]
            print("Prize order updated.")
            return current

    def _ask_positive_int(self, prompt: str) -> int:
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
        print("Select weighting rule:")
        print("  1) Uniform weighting")
        print("  2) Points-based weighting")
        print("  3) Tenure-based weighting")
        while True:
            choice = input("Choice (1-3): ").strip()
            if choice in self.WEIGHT_OPTIONS:
                return self.WEIGHT_OPTIONS[choice]
            print("Please enter 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt: str) -> bool:
        while True:
            text = input(prompt).strip().lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please enter y or n.")
