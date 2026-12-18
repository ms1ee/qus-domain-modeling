"""Interactive lottery rule configuration."""

import re


WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}


class RuleConfigurator:
    """Collects prize configurations from the user."""

    MAX_PRIZES = 5

    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func

    def configure(self):
        """Interactively configure prizes and return the list of prize dicts."""
        self._print("=== Prize Configuration ===")
        self._print(f"You can add up to {self.MAX_PRIZES} prizes. Weight rules:")
        self._print("  1) Uniform weighting: every employee has an equal chance.")
        self._print("  2) Points-based weighting: probability is inversely proportional to points.")
        self._print("  3) Tenure-based weighting: probability is proportional to length of employment.")
        self._print("  (weight of individual = individual metric / total metric)")

        prizes = []
        while len(prizes) < self.MAX_PRIZES:
            self._print(f"\nPrize #{len(prizes) + 1}")
            name = self._input("Prize name (or 'done' to finish): ").strip()
            if name.lower() == "done":
                if prizes:
                    break
                self._print("At least one prize is required.")
                continue
            if not name:
                self._print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in prizes):
                self._print("Prize name must be unique.")
                continue
            quantity = self._ask_quantity()
            weight_rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no(
                "Allow the same employee to be drawn more than once for this prize? (y/n): "
            )
            prizes.append({
                "name": name,
                "quantity": quantity,
                "weight_rule": weight_rule,
                "allow_duplicate": allow_duplicate,
            })
        if len(prizes) >= self.MAX_PRIZES:
            self._print("Maximum number of prizes reached.")
        return prizes

    def _ask_quantity(self):
        while True:
            raw = self._input("Number of items (positive integer): ").strip()
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a positive integer.")
                continue
            if value <= 0:
                self._print("Please enter a positive integer.")
                continue
            return value

    def _ask_weight_rule(self):
        self._print("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
        while True:
            raw = self._input("Select weight rule (1/2/3): ").strip()
            if raw in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[raw]
            self._print("Invalid choice. Enter 1, 2 or 3.")

    def _ask_yes_no(self, prompt):
        while True:
            raw = self._input(prompt).strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            self._print("Please answer y or n.")

    # ------------------------------------------------------------- summaries
    @staticmethod
    def has_repeat_risk(prizes):
        """Winners remain in the pool, so repeated winners are possible when
        there are several prizes or when duplicates are allowed."""
        if not prizes:
            return False
        return len(prizes) > 1 or any(p["allow_duplicate"] for p in prizes)

    def format_summary(self, prizes):
        lines = ["=== Rule Summary ==="]
        for index, prize in enumerate(prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | Items: {prize['quantity']} | "
                f"Weight: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"Repeated wins: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(prizes)}")
        lines.append(f"Total prize slots: {sum(p['quantity'] for p in prizes)}")
        if self.has_repeat_risk(prizes):
            lines.append(
                "WARNING: Risk of repeated winners. Winners remain in the candidate pool, "
                "so the same employee may win more than one prize or slot."
            )
        else:
            lines.append("No repeated-winner risk detected.")
        return "\n".join(lines)

    def print_summary(self, prizes):
        self._print(self.format_summary(prizes))

    @staticmethod
    def reorder(prizes, text):
        """Return prizes in the new order given as e.g. '2,1,3'.

        Raises ValueError when the input is not a permutation of the prize indices.
        """
        tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
        try:
            order = [int(t) for t in tokens]
        except ValueError as exc:
            raise ValueError("请输入以逗号分隔的序号，例如 2,1,3") from exc
        if sorted(order) != list(range(1, len(prizes) + 1)):
            raise ValueError(f"序号必须是 1 到 {len(prizes)} 的一个完整排列")
        return [dict(prizes[i - 1]) for i in order]
