"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from modules.employee_manager import EmployeeManager, ImportFormatError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee summary
3. Preview employees (top 10 by tenure)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results and fairness report
7. Save results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    def run(self):
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_summary()
            elif choice == "3":
                self.preview_employees()
            elif choice == "4":
                self.query_employee()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.view_results()
            elif choice == "7":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    def _has_employees(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path entered.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except ImportFormatError as error:
            print(f"导入失败：{error} 导入已终止。")
            return
        except OSError as error:
            print(f"文件读取失败：{error}")
            return
        print(f"Successfully imported {count} employee(s).")
        print(self.employee_manager.format_summary())

    def show_summary(self):
        if not self._has_employees():
            return
        print(self.employee_manager.format_summary())

    def preview_employees(self):
        if not self._has_employees():
            return
        order = input("Sort by tenure (asc/desc, default asc): ").strip().lower() or "asc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        rows = self.employee_manager.preview(order=order, limit=10)
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Points':<10}{'Tenure(months)':<15}")
        for index, employee in enumerate(rows, start=1):
            print(f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                  f"{employee['score']:<10}{employee['tenure']:<15}")

    def query_employee(self):
        if not self._has_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print("Employee not found.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")

    def run_lottery(self):
        if not self._has_employees():
            return
        prizes = self.rule_configurator.configure()
        if not prizes:
            return
        print("\nStarting the draw...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        print("Draw completed. Use option 6 to view results or option 7 to save them.")

    def view_results(self):
        if not self.display.has_results():
            print("No draw results available. Run the lottery first (option 5).")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.display.has_results():
            print("No draw results available. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
