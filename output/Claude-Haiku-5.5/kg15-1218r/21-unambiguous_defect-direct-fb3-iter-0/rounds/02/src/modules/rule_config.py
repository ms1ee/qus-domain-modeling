"""Lottery rule configuration: prize setup, ordering, summary and confirmation."""

MAX_PRIZES = 5
WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting - every employee has an equal chance"),
    "2": ("score", "Points-based weighting - probability proportional to participation points"),
    "3": ("tenure", "Tenure-based weighting - probability proportional to length of employment"),
}
WEIGHT_LABELS = {"equal": "Uniform", "score": "Points-based", "tenure": "Tenure-based"}


class RuleConfigurator:
    """Interactive configuration of prizes and draw rules."""

    def configure(self):
        """Interactively build the prize list.

        Returns the confirmed list of prize dicts, or None if the user quits.
        """
        prizes = []
        print("\n--- Lottery Rule Configuration ---")
        print("Commands: a = add prize | m <from> <to> = move prize | "
              "r <no.> = remove prize | d = done | q = quit")
        while True:
            self._print_prize_list(prizes)
            raw = input("> ").strip()
            if not raw:
                continue
            parts = raw.split()
            command = parts[0].lower()
            if command == "a":
                if len(prizes) >= MAX_PRIZES:
                    print("At most {} prizes can be configured.".format(MAX_PRIZES))
                    continue
                prize = self._ask_prize(prizes)
                if prize is not None:
                    prizes.append(prize)
            elif command == "m":
                self._move(prizes, parts)
            elif command == "r":
                self._remove(prizes, parts)
            elif command == "d":
                if not prizes:
                    print("Please add at least one prize first.")
                    continue
                self.print_summary(prizes)
                if self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
                    return prizes
            elif command == "q":
                return None
            else:
                print("Unknown command.")

    @staticmethod
    def _print_prize_list(prizes):
        if not prizes:
            print("(no prizes configured)")
            return
        print("Current prizes:")
        for index, prize in enumerate(prizes, start=1):
            print("  {}. {} | quantity {} | {} | repeat winners {}".format(
                index, prize["name"], prize["quantity"],
                WEIGHT_LABELS[prize["weight_rule"]],
                "allowed" if prize["allow_duplicate"] else "not allowed"))

    @staticmethod
    def _parse_position(text, size):
        if not text.isdigit():
            return None
        value = int(text)
        if 1 <= value <= size:
            return value - 1
        return None

    def _move(self, prizes, parts):
        if len(parts) != 3:
            print("Usage: m <from> <to>")
            return
        source = self._parse_position(parts[1], len(prizes))
        target = self._parse_position(parts[2], len(prizes))
        if source is None or target is None:
            print("Invalid prize number.")
            return
        prize = prizes.pop(source)
        prizes.insert(target, prize)

    def _remove(self, prizes, parts):
        if len(parts) != 2:
            print("Usage: r <no.>")
            return
        position = self._parse_position(parts[1], len(prizes))
        if position is None:
            print("Invalid prize number.")
            return
        removed = prizes.pop(position)
        print("Removed prize '{}'.".format(removed["name"]))

    def _ask_prize(self, prizes):
        existing = {p["name"].lower() for p in prizes}
        name = self._ask_name(existing)
        if name is None:
            return None
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_yes_no(
            "Allow repeated winners (winners may also win later prizes)? (y/n): ")
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    @staticmethod
    def _ask_name(existing):
        while True:
            raw = input("Prize name (empty to cancel): ").strip()
            if not raw:
                return None
            if raw.lower() in existing:
                print("Prize name must be unique. Please enter another name.")
                continue
            return raw

    @staticmethod
    def _ask_quantity():
        while True:
            raw = input("Number of items (positive integer): ").strip()
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive integer.")

    @staticmethod
    def _ask_weight_rule():
        print("Weight calculation rule:")
        for key, (_, description) in WEIGHT_CHOICES.items():
            print("  {}. {}".format(key, description))
        while True:
            raw = input("Select 1/2/3: ").strip()
            if raw in WEIGHT_CHOICES:
                return WEIGHT_CHOICES[raw][0]
            print("Please enter 1, 2 or 3.")

    @staticmethod
    def _ask_yes_no(prompt):
        while True:
            raw = input(prompt).strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            print("Please enter y or n.")

    @staticmethod
    def has_repeat_risk(prizes):
        """True if a prize allows repeated winners and is followed by another prize."""
        for index, prize in enumerate(prizes):
            if prize["allow_duplicate"] and index < len(prizes) - 1:
                return True
        return False

    def print_summary(self, prizes):
        print("\n=== Lottery Rule Summary ===")
        for index, prize in enumerate(prizes, start=1):
            print("{}. {} | quantity {} | weighting: {} | repeat winners {}".format(
                index, prize["name"], prize["quantity"],
                WEIGHT_LABELS[prize["weight_rule"]],
                "allowed" if prize["allow_duplicate"] else "not allowed"))
        print("Total number of prizes: {}".format(len(prizes)))
        print("Total number of winners to draw: {}".format(
            sum(prize["quantity"] for prize in prizes)))
        if self.has_repeat_risk(prizes):
            print("WARNING: Repeated winners are possible. Some winners of earlier prizes "
                  "remain in the candidate pool and may win again.")
        else:
            print("No risk of repeated winners.")
