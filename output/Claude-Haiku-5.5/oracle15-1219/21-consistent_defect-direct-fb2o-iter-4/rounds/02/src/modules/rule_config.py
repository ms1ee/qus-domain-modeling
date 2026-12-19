"""Lottery rule configuration: prizes, weighting rules and confirmation."""


WEIGHT_OPTIONS = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}

WEIGHT_LABELS = {
    "equal": "Uniform weighting (equal chance)",
    "score": "Points-based weighting (inversely proportional to points)",
    "tenure": "Tenure-based weighting (proportional to months employed)",
}


class RuleConfigurator:
    """Interactively configures prizes and returns the confirmed prize list."""

    MAX_PRIZES = 5

    def __init__(self, input_func=input):
        self._input = input_func

    def configure(self, employee_count):
        """Return a list of prize dicts, or None if the user cancels."""
        prizes = []
        print("\n=== Lottery Rule Configuration ===")
        print(f"You may configure up to {self.MAX_PRIZES} prizes.")
        while len(prizes) < self.MAX_PRIZES:
            if prizes and not self._yes_no("Add another prize?"):
                break
            prizes.append(self._ask_prize(prizes))

        return self._confirm(prizes, employee_count)

    def _ask_prize(self, existing):
        print(f"\n--- Prize #{len(existing) + 1} ---")
        name = self._ask_unique_name(existing)
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._yes_no(
            "Allow winners of this prize to remain eligible for later prizes?"
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _ask_unique_name(self, existing):
        while True:
            name = self._ask("Prize name: ").strip()
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(p["name"] == name for p in existing):
                print("Prize name must be unique. Please enter another name.")
                continue
            return name

    def _ask_quantity(self):
        while True:
            text = self._ask("Number of items (positive integer): ").strip()
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value <= 0:
                print("Number of items must be a positive integer.")
                continue
            return value

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        for key, rule in WEIGHT_OPTIONS.items():
            print(f"  {key}. {WEIGHT_LABELS[rule]}")
        while True:
            choice = self._ask("Choose 1-3: ").strip()
            if choice in WEIGHT_OPTIONS:
                return WEIGHT_OPTIONS[choice]
            print("Invalid choice. Please enter 1, 2 or 3.")

    def _confirm(self, prizes, employee_count):
        if not prizes:
            print("No prizes configured.")
            return None
        while True:
            self._print_summary(prizes, employee_count)
            choice = self._ask(
                "Enter 'y' to confirm and start the draw, 'o' to reorder prizes, "
                "'n' to cancel: "
            ).strip().lower()
            if choice == "y":
                return prizes
            if choice == "o":
                prizes = self._reorder(prizes)
            elif choice == "n":
                return None
            else:
                print("Invalid input.")

    def _print_summary(self, prizes, employee_count):
        print("\n=== Rule Summary ===")
        for index, prize in enumerate(prizes, start=1):
            duplicate = "Yes" if prize["allow_duplicate"] else "No"
            print(
                f"  {index}. {prize['name']} | items: {prize['quantity']} | "
                f"weight: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeat allowed: {duplicate}"
            )
        total_items = sum(p["quantity"] for p in prizes)
        print(f"Total number of prizes: {len(prizes)}")
        print(f"Total number of items: {total_items}")
        if len(prizes) > 1 and any(p["allow_duplicate"] for p in prizes):
            print("WARNING: Risk of repeated winners across prizes.")
        if total_items > employee_count:
            print("WARNING: Total items exceed the number of employees.")

    def _reorder(self, prizes):
        print("Enter the new order as prize numbers separated by spaces (e.g. 2 1 3).")
        expected = {str(i) for i in range(1, len(prizes) + 1)}
        while True:
            tokens = self._ask("New order: ").split()
            if len(tokens) == len(prizes) and set(tokens) == expected:
                return [prizes[int(t) - 1] for t in tokens]
            print("Invalid order. Each prize number must appear exactly once.")

    def _yes_no(self, question):
        while True:
            answer = self._ask(f"{question} (y/n): ").strip().lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def _ask(self, prompt):
        return self._input(prompt)
