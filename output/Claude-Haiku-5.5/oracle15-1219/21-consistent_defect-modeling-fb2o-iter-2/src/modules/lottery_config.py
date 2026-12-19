MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting: every employee has an equal chance."),
    "2": ("score", "Points-based weighting: probability is inversely proportional to "
                   "participation points."),
    "3": ("tenure", "Tenure-based weighting: probability is proportional to length of "
                    "employment (weight = individual metric / total metric)."),
}

WEIGHT_LABELS = {
    "equal": "Uniform",
    "score": "Points-based (inverse)",
    "tenure": "Tenure-based",
}


class LotteryConfigurator:
    """Interactive configuration of prizes and lottery rules."""

    def __init__(self):
        self._prizes = []

    @property
    def prizes(self):
        return [dict(prize) for prize in self._prizes]

    def has_repeat_risk(self):
        return any(prize["allow_duplicate"] for prize in self._prizes)

    def run_configuration(self):
        """Interactive configuration loop. Returns prize dicts once confirmed, else None."""
        self._prizes = []
        while True:
            print()
            print(self.summary_text() if self._prizes else "No prizes configured yet.")
            print("1. Add prize")
            print("2. Adjust prize order")
            print("3. Finish configuration and review rule summary")
            print("0. Cancel")
            choice = input("Select an option: ").strip()

            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.reorder_prizes()
            elif choice == "3":
                if not self._prizes:
                    print("Please add at least one prize first.")
                    continue
                if self._confirm_summary():
                    return self.prizes
            elif choice == "0":
                return None
            else:
                print("Invalid option.")

    def add_prize(self):
        if len(self._prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes can be configured.")
            return

        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        if any(prize["name"] == name for prize in self._prizes):
            print("Prize name must be unique.")
            return

        quantity = self._read_positive_int("Number of items: ")

        print("Weight calculation rule:")
        for key, (_, description) in WEIGHT_OPTIONS.items():
            print(f"  {key}. {description}")
        while True:
            choice = input("Select weight rule [1-3]: ").strip()
            if choice in WEIGHT_OPTIONS:
                weight_rule = WEIGHT_OPTIONS[choice][0]
                break
            print("Invalid choice, please enter 1, 2 or 3.")

        allow_duplicate = self._read_yes_no(
            "Allow previous winners to win this prize again? (y/n): ")

        self._prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"Prize '{name}' added.")

    def reorder_prizes(self):
        if len(self._prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        for index, prize in enumerate(self._prizes, start=1):
            print(f"  {index}. {prize['name']}")
        raw = input("Enter the new order as comma-separated numbers (e.g. 2,1,3): ")
        try:
            order = [int(part.strip()) - 1 for part in raw.split(",")]
        except ValueError:
            print("Invalid order input.")
            return
        if sorted(order) != list(range(len(self._prizes))):
            print("Order must include each prize number exactly once.")
            return
        self._prizes = [self._prizes[i] for i in order]
        print("Prize order updated.")

    def summary_text(self):
        lines = ["Lottery rule summary:"]
        for index, prize in enumerate(self._prizes, start=1):
            repeat = "Yes" if prize["allow_duplicate"] else "No"
            lines.append(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | repeat wins allowed: {repeat}")
        lines.append(f"Total number of prizes: {len(self._prizes)}")
        if self.has_repeat_risk():
            lines.append("WARNING: There is a risk of repeated winners under this configuration.")
        else:
            lines.append("No risk of repeated winners under this configuration.")
        return "\n".join(lines)

    def _confirm_summary(self):
        print()
        print(self.summary_text())
        return self._read_yes_no("Confirm and start the draw? (y/n): ")

    def _read_positive_int(self, prompt):
        while True:
            raw = input(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            print("Please enter a positive integer.")

    def _read_yes_no(self, prompt):
        while True:
            raw = input(prompt).strip().lower()
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            print("Please enter y or n.")
