"""Interactive lottery rule configuration."""

from utils.console import confirm, prompt

MAX_PRIZES = 5

WEIGHT_OPTIONS = {
    "1": ("equal", "Uniform weighting (every employee has an equal chance)"),
    "2": ("score", "Points-based weighting (probability proportional to participation points)"),
    "3": ("tenure", "Tenure-based weighting (probability proportional to length of employment)"),
}
WEIGHT_LABELS = {rule: label for rule, label in WEIGHT_OPTIONS.values()}


class RuleConfigurator:
    """Collects prize configurations from the user."""

    def __init__(self):
        self.prizes = []

    def get_prizes(self):
        return [dict(prize) for prize in self.prizes]

    def run_interactive(self, employee_count=None):
        """Run the configuration menu.

        Returns the confirmed list of prize dictionaries, or None if the user cancels.
        """
        while True:
            self._print_menu()
            choice = prompt("Select an option: ")
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "4":
                if not self.prizes:
                    print("At least one prize is required.")
                    continue
                self.print_summary(employee_count)
                if confirm("Confirm the rules and start the draw?"):
                    return self.get_prizes()
            elif choice == "0":
                return None
            else:
                print("Invalid option.")

    @staticmethod
    def _print_menu():
        print("\n-- Lottery Rule Configuration --")
        print("1. Add prize")
        print("2. Remove prize")
        print("3. Adjust prize order")
        print("4. Review rule summary and start draw")
        print("0. Cancel and return to main menu")

    def add_prize(self):
        """Add one prize interactively. Returns True if a prize was added."""
        if len(self.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return False

        name = self._ask_name()
        quantity = self._ask_quantity()
        weight_rule = self._ask_weight_rule()
        allow_duplicate = self._ask_allow_duplicate()

        self.prizes.append({
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        })
        print(f"Prize '{name}' added.")
        return True

    def _ask_name(self):
        while True:
            name = prompt("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(prize["name"] == name for prize in self.prizes):
                print("Prize name must be unique.")
                continue
            return name

    @staticmethod
    def _ask_quantity():
        while True:
            value = prompt("Number of items: ")
            if value.isdigit() and int(value) > 0:
                return int(value)
            print("Please enter a positive integer.")

    @staticmethod
    def _ask_weight_rule():
        for key, (_, label) in WEIGHT_OPTIONS.items():
            print(f"  {key}. {label}")
        while True:
            choice = prompt("Choose weight rule [1-3]: ")
            if choice in WEIGHT_OPTIONS:
                return WEIGHT_OPTIONS[choice][0]
            print("Please choose 1, 2 or 3.")

    @staticmethod
    def _ask_allow_duplicate():
        while True:
            answer = prompt("Allow repeated wins for this prize? (y/n): ").lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer y or n.")

    def remove_prize(self):
        if not self.prizes:
            print("No prizes to remove.")
            return
        self._print_prize_list()
        while True:
            value = prompt("Enter the number of the prize to remove (0 to cancel): ")
            if value == "0":
                return
            if value.isdigit() and 1 <= int(value) <= len(self.prizes):
                removed = self.prizes.pop(int(value) - 1)
                print(f"Prize '{removed['name']}' removed.")
                return
            print("Invalid number.")

    def reorder_prizes(self):
        if len(self.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self._print_prize_list()
        expected = list(range(1, len(self.prizes) + 1))
        while True:
            raw = prompt("Enter the new order, e.g. 2,1,3 (0 to cancel): ")
            if raw == "0":
                return
            try:
                order = [int(item.strip()) for item in raw.split(",")]
            except ValueError:
                print("Invalid input.")
                continue
            if sorted(order) == expected:
                self.prizes = [self.prizes[index - 1] for index in order]
                print("Prize order updated.")
                return
            print("Invalid order. Each prize number must appear exactly once.")

    def _print_prize_list(self):
        for index, prize in enumerate(self.prizes, start=1):
            print(f"  {index}. {prize['name']} (x{prize['quantity']})")

    def has_repeat_risk(self):
        """Repeated winners are possible if a prize after the first allows repeat wins."""
        return any(prize["allow_duplicate"] for prize in self.prizes[1:])

    def print_summary(self, employee_count=None):
        print("\n=== Lottery Rule Summary ===")
        for index, prize in enumerate(self.prizes, start=1):
            repeat_text = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"{index}. {prize['name']} | items: {prize['quantity']} | "
                f"weighting: {WEIGHT_LABELS[prize['weight_rule']]} | "
                f"repeated wins: {repeat_text}"
            )
        total_items = sum(prize["quantity"] for prize in self.prizes)
        print(f"Total number of prizes: {len(self.prizes)}")
        print(f"Total number of items: {total_items}")
        if employee_count is not None and total_items > employee_count:
            print(
                f"WARNING: {total_items} items exceed the {employee_count} employees "
                "available; some prizes may not be fully drawn."
            )
        if self.has_repeat_risk():
            print(
                "WARNING: Risk of repeated winners. A prize after the first allows "
                "repeated wins, so an employee who won an earlier prize may win again."
            )
