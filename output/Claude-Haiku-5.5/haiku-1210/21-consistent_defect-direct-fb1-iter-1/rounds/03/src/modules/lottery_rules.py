"""Lottery rule configuration: prizes, weighting rules and summaries."""

from utils.console import print_header, prompt, prompt_int, prompt_yes_no


WEIGHT_RULE_OPTIONS = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform weighting",
    "score": "Points-based weighting",
    "tenure": "Tenure-based weighting",
}

MAX_PRIZES = 5


class LotteryRuleManager:
    def __init__(self):
        self._prizes = []

    def get_prizes(self):
        """Return prize dicts with keys name, quantity, weight_rule, allow_duplicate."""
        return [dict(p) for p in self._prizes]

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self._prizes):
            raise ValueError(f"Prize name '{name}' already exists; names must be unique.")
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Unknown weight calculation rule.")
        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        })

    def move_prize(self, source, target):
        """Move a prize from position source to position target (1-based)."""
        count = len(self._prizes)
        if not (1 <= source <= count and 1 <= target <= count):
            raise ValueError(f"Positions must be between 1 and {count}.")
        prize = self._prizes.pop(source - 1)
        self._prizes.insert(target - 1, prize)

    def has_repeat_risk(self):
        """Repeated winners are possible when a later prize allows duplicates."""
        return any(p["allow_duplicate"] for p in self._prizes[1:])

    def display_summary(self):
        print("\n=== Rule Summary ===")
        print(f"Total number of prizes: {len(self._prizes)}")
        for i, p in enumerate(self._prizes, 1):
            repeat = "allowed" if p["allow_duplicate"] else "not allowed"
            print(
                f"  {i}. {p['name']} | quantity: {p['quantity']} | "
                f"weighting: {WEIGHT_RULE_LABELS[p['weight_rule']]} | "
                f"repeated wins: {repeat}"
            )
        if self.has_repeat_risk():
            print("WARNING: Repeated winners are possible. The same employee may win "
                  "more than one prize.")
        else:
            print("No risk of repeated winners across prizes.")

    def configure_interactively(self):
        """Collect prize configuration from the user. Returns True if any prize exists."""
        self._prizes = []
        print_header("Lottery Rule Configuration")
        print("Weighting rules:")
        print("  1. Uniform weighting: every employee has an equal chance.")
        print("  2. Points-based weighting: probability is inversely proportional to points.")
        print("  3. Tenure-based weighting: probability is proportional to length of employment.")
        print("  Individual weight = individual metric value / total metric value.")

        while len(self._prizes) < MAX_PRIZES:
            name = prompt("Prize name: ")
            quantity = prompt_int("Number of items (positive integer): ", minimum=1)
            print("Select weight calculation rule:")
            for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
                print(f"  {key}. {label}")
            rule = None
            while rule is None:
                choice = prompt("Choice (1/2/3): ")
                if choice in WEIGHT_RULE_OPTIONS:
                    rule = WEIGHT_RULE_OPTIONS[choice][0]
                else:
                    print("Please enter 1, 2 or 3.")
            allow_duplicate = prompt_yes_no("Allow repeated wins for this prize? (y/n): ")
            try:
                self.add_prize(name, quantity, rule, allow_duplicate)
                print(f"Prize '{name.strip()}' added.")
            except ValueError as exc:
                print(f"Invalid configuration: {exc}")
                continue

            if len(self._prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not prompt_yes_no("Add another prize? (y/n): "):
                break

        if not self._prizes:
            return False

        if len(self._prizes) > 1 and prompt_yes_no("Adjust prize order? (y/n): "):
            self._adjust_order()
        return True

    def _adjust_order(self):
        while True:
            self.display_summary_names()
            raw = prompt("Enter source and target positions (e.g. 3 1), or press Enter to finish: ")
            if not raw:
                break
            parts = raw.split()
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                print("Please enter two positions separated by a space.")
                continue
            try:
                self.move_prize(int(parts[0]), int(parts[1]))
            except ValueError as exc:
                print(f"Invalid move: {exc}")

    def display_summary_names(self):
        for i, p in enumerate(self._prizes, 1):
            print(f"  {i}. {p['name']}")
