"""Entry point: interactive command-line interface for the lottery system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from utils.console import ask, enable_ansi  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
=== Cheng Qingdao District 1 Lottery System ===
1. Import employee list
2. View employee statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
"""


class LotteryApp:
    """Coordinates the modules through the console menu."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    def run(self):
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview()
            elif choice == "4":
                self.query_employee()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.view_results()
            elif choice == "7":
                self.view_fairness()
            elif choice == "8":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                return 0
            else:
                print("Invalid option, please try again.")

    def import_employees(self):
        path = ask("Enter the path of the employee list (CSV/TXT): ")
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {len(employees)} 条记录。")
        print(self.manager.format_statistics())

    def show_statistics(self):
        print(self.manager.format_statistics())

    def preview(self):
        if not self.manager.employees:
            print("No employee data loaded.")
            return
        order = ask("Sort by length of employment (asc/desc): ").lower()
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        print(f"{'Name':<12}{'Employee ID':<14}{'Points':<10}{'Tenure(months)':<15}")
        for employee in self.manager.preview(order):
            print(f"{employee['name']:<12}{employee['employee_id']:<14}"
                  f"{employee['score']:<10}{employee['tenure']:<15}")
        query = ask("Enter an employee ID to query (or press Enter to skip): ")
        if query:
            self._print_employee(query)

    def query_employee(self):
        if not self.manager.employees:
            print("No employee data loaded.")
            return
        self._print_employee(ask("Enter employee ID: "))

    def _print_employee(self, employee_id):
        employee = self.manager.query_by_id(employee_id)
        if employee is None:
            print(f"Employee ID {employee_id} not found.")
            return
        print(f"Name: {employee['name']}\nEmployee ID: {employee['employee_id']}\n"
              f"Department: {self.manager.department_of(employee)}\n"
              f"Participation points: {employee['score']}\n"
              f"Length of employment: {employee['tenure']} months")

    def run_lottery(self):
        employees = self.manager.employees
        if not employees:
            print("Please import an employee list first.")
            return
        if not self.rules.interactive_configure():
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(employees, self.rules.prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    enable_ansi()
    app = LotteryApp()
    try:
        return app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
