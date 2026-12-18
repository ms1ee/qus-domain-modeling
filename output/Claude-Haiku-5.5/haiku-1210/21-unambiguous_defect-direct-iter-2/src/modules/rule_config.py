"""Lottery rule configuration: prizes, ordering and summary."""

from utils.console import Console


MAX_PRIZES = 5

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


class RuleConfig:
    """Collects and manages prize configurations."""

    def __init__(self, console=None):
        self._console = console or Console()
        self._prizes = []

    @property
    def prizes(self):
        """Return a copy of the configured prize dictionaries (in draw order)."""
        return [dict(p) for p in self._prizes]

    def _name_taken(self, name):
        return any(p["name"].casefold() == name.casefold() for p in self._prizes)

    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        """Validate and append a prize. Raises ValueError on invalid input."""
        if len(self._prizes) >= MAX_PRIZES:
            raise ValueError(f"A maximum of {MAX_PRIZES} prizes is allowed.")
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if self._name_taken(name):
            raise ValueError(f"Prize name '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Number of items must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        prize = {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": bool(allow_duplicate),
        }
        self._prizes.append(prize)
        return dict(prize)

    def configure(self):
        """Interactively configure prizes. Returns the list of prize dictionaries."""
        c = self._console
        self._prizes = []
        c.print("=== Lottery Rule Configuration ===")
        c.print("Weighting rules:")
        c.print("  1. Uniform weighting: every employee has an equal chance.")
        c.print("  2. Points-based weighting: probability proportional to participation points.")
        c.print("  3. Tenure-based weighting: probability proportional to length of employment.")
        self._prompt_prize()
        while len(self._prizes) < MAX_PRIZES:
            if not c.ask_yes_no("Add another prize? (y/n): "):
                break
            self._prompt_prize()
        if len(self._prizes) >= MAX_PRIZES:
            c.print(f"Maximum of {MAX_PRIZES} prizes reached.", "yellow")
        return self.prizes

    def _prompt_prize(self):
        c = self._console
        c.print(f"-- Prize {len(self._prizes) + 1} (maximum {MAX_PRIZES}) --")
        while True:
            name = c.ask("Prize name (must be unique): ")
            if not name:
                c.print("Prize name cannot be empty.")
                continue
            if self._name_taken(name):
                c.print(f"Prize name '{name}' already exists. Please choose another.")
                continue
            break
        quantity = c.ask_int("Number of items (positive integer): ", minimum=1)
        while True:
            choice = c.ask("Weight rule [1: uniform, 2: points, 3: tenure]: ")
            if choice in WEIGHT_RULE_OPTIONS:
                weight_rule = WEIGHT_RULE_OPTIONS[choice][0]
                break
            c.print("Please enter 1, 2 or 3.")
        allow_duplicate = c.ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        prize = self.add_prize(name, quantity, weight_rule, allow_duplicate)
        c.print(f"Prize added: {prize['name']} (order {len(self._prizes)}).", "green")

    def adjust_order(self):
        """Interactively adjust the draw order of the prizes."""
        c = self._console
        if not self._prizes:
            return
        while True:
            c.print("=== Current Prize Order ===")
            for idx, prize in enumerate(self._prizes, 1):
                c.print(f"  {idx}. {prize['name']} (quantity: {prize['quantity']})")
            command = c.ask("Enter 'u N' to move up, 'd N' to move down, or 'done': ").lower().split()
            if not command:
                continue
            if command == ["done"]:
                break
            if len(command) == 2 and command[0] in ("u", "d") and command[1].isdigit():
                index = int(command[1]) - 1
                if not 0 <= index < len(self._prizes):
                    c.print("Invalid prize number.")
                    continue
                if command[0] == "u" and index > 0:
                    self._prizes[index - 1], self._prizes[index] = self._prizes[index], self._prizes[index - 1]
                elif command[0] == "d" and index < len(self._prizes) - 1:
                    self._prizes[index + 1], self._prizes[index] = self._prizes[index], self._prizes[index + 1]
                continue
            c.print("Invalid command.")

    def summary_lines(self):
        """Build the rule summary as a list of text lines."""
        lines = ["=== Rule Summary ===", f"Total number of prizes: {len(self._prizes)}"]
        for idx, prize in enumerate(self._prizes, 1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            lines.append(
                f"  {idx}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | repeated wins: {repeat_text}"
            )
        if any(p["allow_duplicate"] for p in self._prizes):
            lines.append(
                "WARNING: Risk of repeated winners - some prizes allow repeated wins, "
                "so the same employee may win more than one prize."
            )
        else:
            lines.append("Risk of repeated winners: none (winners are removed after each prize).")
        return lines

    def print_summary(self):
        """Print the rule summary, highlighting the repeated-winner risk."""
        for line in self.summary_lines():
            if line.startswith("WARNING"):
                self._console.print(line, "yellow")
            else:
                print(line)

    def confirm(self):
        """Ask the user to confirm and start the draw."""
        return self._console.ask_yes_no("Confirm and start the draw? (y/n): ")
