"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Ensure the src directory is importable when this file is executed directly.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportFormatError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee summary
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Menu actions
    # ------------------------------------------------------------------ #
    def import_list(self):
        path = input("Enter the employee file path (CSV/text): ").strip().strip('"')
        if not path:
            print("No file path entered.")
            return
        try:
            employees = self.manager.load_file(path)
        except ImportFormatError as exc:
            print(f"错误：{exc}")
            return
        except OSError as exc:
            print(f"Unable to read file: {exc}")
            return
        print(f"Imported {len(employees)} employee(s) successfully.")
        self.manager.print_summary()
        self.has_results = False
        self.display.set_results({})

    def show_summary(self):
        if not self._require_employees():
            return
        self.manager.print_summary()

    def preview(self):
        if not self._require_employees():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip()
        descending = choice == "2"
        self.manager.print_preview(descending=descending)

    def query(self):
        if not self._require_employees():
            return
        emp_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(emp_id)
        if employee is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        self.manager.print_employee(employee)

    def run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.configurator.interactive_configure(len(self.manager.employees))
        if not prizes:
            print("Lottery not started.")
            return
        print("\nStarting the draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed. Use option 6 to view results, option 7 for the fairness report.")

    def view_results(self):
        if not self._require_results():
            return
        self.display.display_results()

    def show_fairness(self):
        if not self._require_results():
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._require_results():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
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
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
