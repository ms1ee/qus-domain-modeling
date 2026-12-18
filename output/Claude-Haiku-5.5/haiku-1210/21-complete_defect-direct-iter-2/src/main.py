"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Make the src/ directory importable regardless of the current working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError, format_employee_row, HEADER_LINE  # noqa: E402
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS, MAX_PRIZES  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive menu-driven application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.show_fairness_report,
            "9": self.save_outputs,
        }
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except EmployeeImportError as exc:
                print(f"导入终止：{exc}")
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")

    @staticmethod
    def _print_menu():
        print()
        print("==== Cheng Qingdao District 1 Lottery System ====")
        print("1. Import employee list")
        print("2. Show employee statistics")
        print("3. Preview employees (top 10 by tenure)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules")
        print("6. Run lottery")
        print("7. View draw results")
        print("8. Show fairness report")
        print("9. Save results and report to TXT")
        print("0. Exit")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_int(self, prompt):
        while True:
            text = self._ask(prompt)
            try:
                return int(text)
            except ValueError:
                print("Please enter a valid integer.")

    def _ask_yes_no(self, prompt):
        return self._ask(prompt).lower() in ("y", "yes")

    def _require_employees(self):
        employees = self.employee_manager.employees
        if not employees:
            print("No employee data loaded. Please import an employee list first.")
            return None
        return employees

    def _require_results(self):
        if not self.results:
            print("No draw results available. Please run the lottery first.")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Employee actions
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._ask("Enter employee list file path (CSV/TXT): ")
        employees = self.employee_manager.import_file(path)
        self.results = None
        print(f"Imported {len(employees)} employee(s) successfully.")
        self.show_statistics()

    def show_statistics(self):
        if self._require_employees() is None:
            return
        print(self.employee_manager.format_statistics())

    def preview_employees(self):
        if self._require_employees() is None:
            return
        print("Sort by length of employment:")
        print("  1) Ascending")
        print("  2) Descending")
        ascending = self._ask("Select (1/2, default 1): ") != "2"
        rows = self.employee_manager.preview_by_tenure(ascending=ascending, limit=10)
        print(f"Top {len(rows)} record(s) sorted by tenure ({'ascending' if ascending else 'descending'}):")
        print(HEADER_LINE)
        for index, employee in enumerate(rows, start=1):
            print(format_employee_row(index, employee))

    def query_employee(self):
        if self._require_employees() is None:
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(HEADER_LINE)
        print(format_employee_row(1, employee))

    # ------------------------------------------------------------------ #
    # Rule configuration
    # ------------------------------------------------------------------ #
    def configure_rules(self):
        while True:
            print()
            print(self.rule_config.format_summary())
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "0":
                break
            try:
                if choice == "1":
                    self._add_prize()
                elif choice == "2":
                    self._remove_prize()
                elif choice == "3":
                    self._move_prize()
                else:
                    print("Invalid option, please try again.")
            except ValueError as exc:
                print(f"Error: {exc}")

    def _add_prize(self):
        if len(self.rule_config) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Number of items (positive integer): ")
        print("Weighting rule:")
        for key, rule in WEIGHT_CHOICES.items():
            print(f"  {key}) {WEIGHT_RULE_LABELS[rule]}")
        rule_choice = self._ask("Select (1/2/3): ")
        if rule_choice not in WEIGHT_CHOICES:
            raise ValueError("Invalid weighting rule selection.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        self.rule_config.add_prize(name, quantity, WEIGHT_CHOICES[rule_choice], allow_duplicate)
        print(f"Prize '{name}' added.")

    def _remove_prize(self):
        if len(self.rule_config) == 0:
            print("No prizes to remove.")
            return
        index = self._ask_int("Prize number to remove: ")
        self.rule_config.remove_prize(index - 1)
        print("Prize removed.")

    def _move_prize(self):
        if len(self.rule_config) < 2:
            print("At least two prizes are required to change the order.")
            return
        source = self._ask_int("Prize number to move: ")
        target = self._ask_int("New position: ")
        self.rule_config.move_prize(source - 1, target - 1)
        print("Prize order updated.")

    # ------------------------------------------------------------------ #
    # Draw and results
    # ------------------------------------------------------------------ #
    def run_draw(self):
        employees = self._require_employees()
        if employees is None:
            return
        prizes = self.rule_config.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure lottery rules first.")
            return

        print()
        print(self.rule_config.format_summary())
        print(f"Total prizes: {len(prizes)}")
        if self.rule_config.has_repeat_risk():
            print("WARNING: There is a risk of repeated winners. "
                  "The same employee may win more than one prize.")
        if not self._ask_yes_no("Confirm rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        self.results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if not self._require_results():
            return
        self.display.set_results(self.results)
        self.display.display_results()

    def show_fairness_report(self):
        employees = self._require_employees()
        if employees is None or not self._require_results():
            return
        self.display.set_results(self.results)
        self.display.display_fairness_report(employees)

    def save_outputs(self):
        employees = self._require_employees()
        if employees is None or not self._require_results():
            return
        self.display.set_results(self.results)
        path = self.display.save_report(employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
