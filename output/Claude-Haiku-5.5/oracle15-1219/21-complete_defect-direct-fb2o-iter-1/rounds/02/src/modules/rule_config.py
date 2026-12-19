"""Lottery rule (prize) configuration."""


WEIGHT_RULE_CHOICES = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}

WEIGHT_RULE_LABELS = {
    "equal": "Uniform",
    "score": "Points-based",
    "tenure": "Tenure-based",
}


class RuleConfig:
    """Holds the configured prizes and drives the interactive configuration."""

    MAX_PRIZES = 5

    def __init__(self):
        self.prizes = []

    # ------------------------------------------------------------------ #
    # Data operations
    # ------------------------------------------------------------------ #
    def add_prize(self, name, quantity, weight_rule, allow_duplicate):
        name = str(name).strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if any(p["name"] == name for p in self.prizes):
            raise ValueError(f"Prize name '{name}' already exists.")
        if len(self.prizes) >= self.MAX_PRIZES:
            raise ValueError(f"At most {self.MAX_PRIZES} prizes can be configured.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if weight_rule not in WEIGHT_RULE_LABELS:
            raise ValueError("Weight rule must be 'equal', 'score' or 'tenure'.")
        if not isinstance(allow_duplicate, bool):
            raise ValueError("allow_duplicate must be a boolean.")
        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })

    def remove_prize(self, index):
        if not 0 <= index < len(self.prizes):
            raise IndexError("Invalid prize index.")
        return self.prizes.pop(index)

    def move_prize(self, index, offset):
        new_index = index + offset
        if not (0 <= index < len(self.prizes) and 0 <= new_index < len(self.prizes)):
            raise IndexError("Cannot move prize further.")
        self.prizes[index], self.prizes[new_index] = self.prizes[new_index], self.prizes[index]

    def get_prizes(self):
        return [dict(p) for p in self.prizes]

    def has_duplicate_risk(self):
        """A repeated-winner risk exists when a prize that is followed by other prizes
        allows repeated wins, since its winners may win again in later draws."""
        return any(p["allow_duplicate"] for p in self.prizes[:-1])

    def summary_text(self):
        lines = ["", "--- Rule Summary ---"]
        if not self.prizes:
            lines.append("No prizes configured.")
        for index, prize in enumerate(self.prizes, start=1):
            lines.append(
                f"{index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULE_LABELS[prize['weight_rule']]} | "
                f"repeat wins allowed: {'Yes' if prize['allow_duplicate'] else 'No'}"
            )
        lines.append(f"Total number of prizes: {len(self.prizes)}")
        if self.has_duplicate_risk():
            lines.append(
                "[WARNING] Risk of repeated winners: some prizes allow repeated wins, "
                "so a person may win more than one prize."
            )
        lines.append("")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Interactive configuration
    # ------------------------------------------------------------------ #
    def configure_interactive(self, input_func=input):
        """Walk the user through prize configuration. Returns True if the user confirms the draw."""
        print("\n=== Lottery Rule Configuration ===")
        print("Weighting rules:")
        for key, (_, description) in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {description}")

        while len(self.prizes) < self.MAX_PRIZES:
            answer = input_func(f"Add a prize? ({len(self.prizes)}/{self.MAX_PRIZES} added) [y/n]: ").lower()
            if not answer.startswith("y"):
                break
            self._prompt_and_add_prize(input_func)

        if not self.prizes:
            print("No prizes configured. Returning to main menu.")
            return False

        print(self.summary_text())

        if len(self.prizes) > 1 and input_func("Adjust prize order? [y/n]: ").lower().startswith("y"):
            self._prompt_reorder(input_func)
            print(self.summary_text())

        answer = input_func("Confirm and start the draw? [y/n]: ").lower()
        return answer.startswith("y")

    def _prompt_and_add_prize(self, input_func):
        while True:
            name = input_func("Prize name (must be unique): ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in self.prizes):
                print("This prize name already exists.")
                continue
            break

        while True:
            text = input_func("Number of items (positive integer): ").strip()
            if text.isdigit() and int(text) > 0:
                quantity = int(text)
                break
            print("Please enter a positive integer.")

        print("Weight calculation rule:")
        for key, (_, description) in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {description}")
        while True:
            choice = input_func("Choose 1/2/3: ").strip()
            if choice in WEIGHT_RULE_CHOICES:
                weight_rule = WEIGHT_RULE_CHOICES[choice][0]
                break
            print("Invalid choice.")

        while True:
            answer = input_func("Allow repeated wins? [y/n]: ").strip().lower()
            if answer in ("y", "n"):
                allow_duplicate = answer == "y"
                break
            print("Please enter y or n.")

        self.add_prize(name, quantity, weight_rule, allow_duplicate)
        print(f"Prize '{name}' added.")

    def _prompt_reorder(self, input_func):
        print("Enter a command such as '2 up' or '3 down' (prize number and direction).")
        print("Press Enter on an empty line to finish.")
        while True:
            print(self._order_listing())
            command = input_func("Reorder command: ").strip().lower()
            if not command:
                break
            parts = command.split()
            if len(parts) != 2 or not parts[0].isdigit() or parts[1] not in ("up", "down"):
                print("Invalid command. Example: '2 up'.")
                continue
            index = int(parts[0]) - 1
            offset = -1 if parts[1] == "up" else 1
            try:
                self.move_prize(index, offset)
            except IndexError:
                print("Cannot move that prize in that direction.")

    def _order_listing(self):
        return "\n".join(f"  {i}. {p['name']}" for i, p in enumerate(self.prizes, start=1))
