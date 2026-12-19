"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


WEIGHT_CHOICES = {
    "1": ("equal", "Uniform weighting"),
    "2": ("score", "Points-based weighting"),
    "3": ("tenure", "Tenure-based weighting"),
}
MAX_PRIZES = 5


class LotteryApp:
    """Interactive command-line controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.source_path = ""
        self.prizes = []
        self.rule_confirmed = False
        self.draw_completed = False

    # ------------------------------------------------------------ utilities
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _confirm(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes")

    def _require_employees(self):
        if not self.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _reset_draw_state(self):
        self.rule_confirmed = False
        self.draw_completed = False

    # ----------------------------------------------------------------- menu
    def _print_menu(self):
        print()
        print("========== Lottery Menu ==========")
        print("1. Import employee list")
        print("2. View employee statistics")
        print("3. Preview / query employees")
        print("4. Configure lottery rules")
        print("5. Adjust prize order")
        print("6. Execute lottery")
        print("7. View draw results")
        print("8. View fairness report")
        print("9. Save results and report to TXT")
        print("0. Exit")

    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        actions = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_or_query,
            "4": self._configure_rules,
            "5": self._adjust_prize_order,
            "6": self._execute_draw,
            "7": self._view_results,
            "8": self._view_fairness,
            "9": self._save_outputs,
        }
        try:
            while True:
                self._print_menu()
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    break
                action = actions.get(choice)
                if action is None:
                    print("Invalid option, please try again.")
                    continue
                action()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    # ------------------------------------------------------------- actions
    def _import_employees(self):
        path = self._ask("Enter the path of the employee list (CSV/TXT): ").strip('"')
        try:
            employees = self.manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        self.employees = employees
        self.source_path = path
        self._reset_draw_state()
        print(f"Imported {len(employees)} employees from: {path}")
        self.manager.print_statistics(self.employees)

    def _show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_statistics(self.employees)

    def _preview_or_query(self):
        if not self._require_employees():
            return
        print("1. Preview top 10 by tenure (ascending)")
        print("2. Preview top 10 by tenure (descending)")
        print("3. Query by employee ID")
        print("0. Back")
        choice = self._ask("Select an option: ")
        if choice == "1":
            print("Top 10 records by length of employment (ascending):")
            self.manager.print_records(self.manager.preview(self.employees, ascending=True))
        elif choice == "2":
            print("Top 10 records by length of employment (descending):")
            self.manager.print_records(self.manager.preview(self.employees, ascending=False))
        elif choice == "3":
            employee_id = self._ask("Enter employee ID: ")
            record = self.manager.find_by_id(self.employees, employee_id)
            if record is None:
                print(f"No employee found with ID: {employee_id}")
            else:
                self.manager.print_records([record])
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def _input_prize(self):
        while True:
            name = self._ask("Prize name: ")
            if not name:
                print("Prize name cannot be empty.")
                continue
            if any(prize["name"] == name for prize in self.prizes):
                print("Prize name already exists. Please use a unique name.")
                continue
            break

        while True:
            quantity_text = self._ask("Number of items (positive integer): ")
            if quantity_text.isdigit() and int(quantity_text) > 0:
                quantity = int(quantity_text)
                break
            print("Please enter a positive integer.")

        print("Weight rule:")
        for key, (_, label) in WEIGHT_CHOICES.items():
            print(f"  {key}. {label}")
        while True:
            choice = self._ask("Select weight rule (1-3): ")
            if choice in WEIGHT_CHOICES:
                weight_rule = WEIGHT_CHOICES[choice][0]
                break
            print("Invalid choice.")

        allow_duplicate = self._confirm(
            "Allow repeated wins (winners remain eligible for later prizes)? (y/n): "
        )
        return {
            "name": name,
            "quantity": quantity,
            "weight_rule": weight_rule,
            "allow_duplicate": allow_duplicate,
        }

    def _print_rule_summary(self):
        print()
        print("---------- Rule Summary ----------")
        total_items = 0
        for index, prize in enumerate(self.prizes, start=1):
            label = dict((v[0], v[1]) for v in WEIGHT_CHOICES.values())[prize["weight_rule"]]
            print(
                f"{index}. {prize['name']} | items: {prize['quantity']} | weight: {label} | "
                f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )
            total_items += prize["quantity"]
        print(f"Total number of prizes: {len(self.prizes)}")
        print(f"Total number of items: {total_items}")
        if self._repeat_risk():
            print(
                "WARNING: Risk of repeated winners - an employee may win more than one prize "
                "because some prizes allow repeats."
            )
        if total_items > len(self.employees):
            print("WARNING: Total number of items exceeds the number of employees.")
        print("----------------------------------")

    def _repeat_risk(self):
        return any(prize["allow_duplicate"] for prize in self.prizes[:-1])

    def _configure_rules(self):
        if not self._require_employees():
            return
        self.prizes = []
        self._reset_draw_state()
        while len(self.prizes) < MAX_PRIZES:
            self.prizes.append(self._input_prize())
            if len(self.prizes) >= MAX_PRIZES:
                print("Maximum of 5 prizes reached.")
                break
            if not self._confirm("Add another prize? (y/n): "):
                break
        self._print_rule_summary()
        if self._confirm("Confirm the rules and proceed to the draw? (y/n): "):
            self.rule_confirmed = True
            print("Rules confirmed. You can now execute the lottery (option 6).")
        else:
            print("Rules not confirmed. Reconfigure the rules (option 4) before drawing.")

    def _adjust_prize_order(self):
        if not self.prizes:
            print("No prizes configured yet (option 4).")
            return
        print("Current prize order:")
        for index, prize in enumerate(self.prizes, start=1):
            print(f"  {index}. {prize['name']} (items: {prize['quantity']})")
        raw = self._ask("Enter the new order as prize numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if sorted(order) != list(range(1, len(self.prizes) + 1)):
            print("Invalid order: each prize number must appear exactly once.")
            return
        self.prizes = [self.prizes[index - 1] for index in order]
        print("New prize order:")
        for index, prize in enumerate(self.prizes, start=1):
            print(f"  {index}. {prize['name']}")

    def _execute_draw(self):
        if not self._require_employees():
            return
        if not self.prizes or not self.rule_confirmed:
            print("Please configure and confirm the lottery rules first (option 4).")
            return
        if self.draw_completed and not self._confirm(
            "A draw already exists. Run a new draw and replace results? (y/n): "
        ):
            return
        if not self._confirm("Start the draw now? (y/n): "):
            return
        try:
            results = self.engine.execute_lottery(self.employees, self.prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.draw_completed = True
        print("Draw completed.")
        self.display.display_fairness_report(self.employees)

    def _view_results(self):
        if not self.draw_completed:
            print("No draw has been completed yet (option 6).")
            return
        self.display.display_results()

    def _view_fairness(self):
        if not self.draw_completed:
            print("No draw has been completed yet (option 6).")
            return
        self.display.display_fairness_report(self.employees)

    def _save_outputs(self):
        if not self.draw_completed:
            print("No draw has been completed yet (option 6).")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
