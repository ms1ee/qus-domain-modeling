"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Preview employee list (top 10 by tenure)
 3. Query employee by ID
 4. Configure rules and run lottery
 5. View draw results
 6. View fairness report
 7. Save results and report to TXT
 0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._preview()
            elif choice == "3":
                self._query()
            elif choice == "4":
                self._run_lottery()
            elif choice == "5":
                self.display.display_results()
            elif choice == "6":
                self.display.display_fairness_report(self.employee_manager.employees)
            elif choice == "7":
                self._save_report()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            self.employee_manager.load(path)
        except ValueError as exc:
            print(f"错误：{exc}")
            return
        print(self.employee_manager.format_statistics())

    def _preview(self):
        if not self._ensure_data():
            return
        order = input("Sort by tenure: 1) descending  2) ascending [1]: ").strip()
        descending = order != "2"
        rows = self.employee_manager.preview(descending=descending)
        print(EmployeeManager.format_rows(rows))

    def _query(self):
        if not self._ensure_data():
            return
        employee_id = input("Enter employee ID: ").strip()
        record = self.employee_manager.query(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(EmployeeManager.format_rows([record]))

    def _run_lottery(self):
        if not self._ensure_data():
            return
        prizes = self.rule_configurator.configure()
        if not prizes:
            print("Lottery configuration cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        self.display.set_results(results)
        print("Draw completed.\n")
        self.display.display_results()

    def _save_report(self):
        employees = self.employee_manager.employees
        if not employees:
            print("No employee data loaded; nothing to save.")
            return
        path = self.display.save_report(employees)
        print(f"Results saved to: {path}")

    def _ensure_data(self):
        if not self.employee_manager.has_data():
            print("Please import the employee list first (option 1).")
            return False
        return True


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
