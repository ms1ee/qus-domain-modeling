"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager, print_employee_table  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Employee statistics
3. Preview employees (top 10 by tenure)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Command-line controller wiring all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results_available = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except (KeyboardInterrupt, EOFError):
                print("\nOperation interrupted.")
                return

    def _require_employees(self):
        if not self.manager.has_employees():
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self.results_available:
            print("No draw results yet. Run the lottery first (option 5).")
            return False
        return True

    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path, self.file_utils)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {count} 名员工。")
        self.manager.print_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_statistics()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure - ascending or descending? (asc/desc) [desc]: ").strip().lower()
        self.manager.print_preview(ascending=(order == "asc"))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print_employee_table([emp])

    def run_lottery(self):
        if not self._require_employees():
            return
        employees = self.manager.employees
        configurator = RuleConfigurator()
        prizes = configurator.configure(employee_count=len(employees))
        if prizes is None:
            return
        print("\nStarting the draw...")
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.results_available = True
        print("\nDraw completed.")
        self.display.display_results()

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
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")


if __name__ == "__main__":
    main()
