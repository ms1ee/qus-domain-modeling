"""Interactive lottery rule configuration: prizes, weights, repeat policy, order."""

import re


MAX_PRIZES = 5

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

WEIGHT_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

WEIGHT_EXPLANATION = (
    "Weighting rules:\n"
    "  1. Uniform weighting   - every employee has an equal chance.\n"
    "  2. Points-based        - probability proportional to participation points\n"
    "                           (individual weight = points / total points).\n"
    "  3. Tenure-based        - probability proportional to length of employment\n"
    "                           (individual weight = tenure / total tenure)."
)

REPEAT_EXPLANATION = (
    "Repeat allowed = Yes: winners of this prize stay in the candidate pool for later prizes.\n"
    "Repeat allowed = No : winners of this prize are removed from the pool for later prizes."
)


class RuleConfigurator:
    """Collects prize rules from the user and displays a confirmation summary."""

    def __init__(self, input_func=input, output_func=print):
        self._ask = input_func
        self._say = output_func

    def configure(self, employee_count: int = None):
        """Run the configuration dialog.

        Returns:
            list of prize dicts (keys: name, quantity, weight_rule, allow_duplicate),
            or None if the user did not confirm.
        """
        prizes = []
        self._say("=== Lottery Rule Configuration ===")
        self._say(WEIGHT_EXPLANATION)
        self._say(REPEAT_EXPLANATION)
        while True:
            prizes.append(self._ask_prize(prizes))
            if len(prizes) >= MAX_PRIZES:
                self._say(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        self._adjust_order(prizes)
        self.show_summary(prizes, employee_count)
        if self._ask_yes_no("Confirm rules and start the draw? (y/n): "):
            return prizes
        self._say("Draw cancelled. Rules were not confirmed.")
        return None

    def _ask_prize(self, existing: list) -> dict:
        existing_names = {p["name"] for p in existing}
        while True:
            name = self._ask("Prize name: ").strip()
            if not name:
                self._say("Prize name cannot be empty.")
                continue
            if name in existing_names:
                self._say(f"Prize name '{name}' already exists. Names must be unique.")
                continue
            break

        while True:
            text = self._ask("Number of items (positive integer): ").strip()
            if re.fullmatch(r"[1-9]\d*", text):
                quantity = int(text)
                break
            self._say("Please enter a positive integer.")

        self._say("Weight calculation rule:")
        for key, rule in WEIGHT_CHOICES.items():
            self._say(f"  {key}. {WEIGHT_LABELS[rule]}")
        while True:
            choice = self._ask("Select weight rule (1-3): ").strip()
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice]
                break
            self._say("Invalid choice. Please enter 1, 2 or 3.")

        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _adjust_order(self, prizes: list) -> None:
        if len(prizes) < 2:
            return
        while True:
            self._say("Current prize order:")
            for index, prize in enumerate(prizes, start=1):
                self._say(f"  {index}. {prize['name']}")
            text = self._ask(
                "Swap two positions to change order (e.g. '1 2'), or press Enter to skip: "
            ).strip()
            if not text:
                return
            parts = text.replace(",", " ").split()
            if (
                len(parts) != 2
                or not all(part.isdigit() for part in parts)
                or not all(1 <= int(part) <= len(prizes) for part in parts)
            ):
                self._say("Invalid input. Enter two valid positions, e.g. '1 2'.")
                continue
            first, second = int(parts[0]) - 1, int(parts[1]) - 1
            prizes[first], prizes[second] = prizes[second], prizes[first]

    def show_summary(self, prizes: list, employee_count: int = None) -> bool:
        """Display the rule summary. Returns True if there is a repeated-winner risk."""
        self._say("=== Rule Summary ===")
        for index, prize in enumerate(prizes, start=1):
            self._say(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        total_items = sum(p["quantity"] for p in prizes)
        self._say(f"Total number of prizes: {len(prizes)}")
        self._say(f"Total number of items: {total_items}")

        if employee_count is not None and total_items > employee_count:
            self._say(
                f"Warning: total items ({total_items}) exceed participants ({employee_count}); "
                "later prizes may not have enough candidates."
            )

        risk = any(p["allow_duplicate"] for p in prizes[:-1])
        if risk:
            self._say(
                "Warning: risk of repeated winners - a winner of a prize that allows repeats "
                "may also win a later prize."
            )
        else:
            self._say("No risk of repeated winners.")
        return risk

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._ask(prompt).strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            self._say("Please enter y or n.")
