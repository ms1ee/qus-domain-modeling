"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

# Make the src/ directory importable when this file is executed from any working directory.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Show employee list statistics
 3. Preview employees (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery rules and draw
 6. View draw results
 7. Show fairness report
 8. Save draw results and fairness report (TXT)
 0. Exit
----------------------------------------------
"""


class LotteryApp:
    """Interactive controller that wires all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.configurator = LotteryConfigurator()
        self.has_draw = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

    def import_list(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.employee_manager.import_from_file(path)
        except EmployeeImportError as exc:
            print("导入失败：{}".format(exc))
            return
        self.has_draw = False
        self.display.set_results({})
        print("Import succeeded: {} employee(s) loaded.".format(len(employees)))
        self.employee_manager.print_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.employee_manager.print_statistics()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: [a] ascending / [d] descending (default a): ").strip().lower()
        descending = order == "d"
        records = self.employee_manager.preview(self.employees, descending=descending)
        title = "Top {} by length of employment ({})".format(
            len(records), "descending" if descending else "ascending")
        self.employee_manager.print_records(records, title)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        record = self.employee_manager.find_by_id(self.employees, employee_id)
        if record is None:
            print("No employee found with ID '{}'.".format(employee_id))
            return
        self.employee_manager.print_records([record], "Query result")

    def run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            return
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.show_results()

    def view_results(self):
        self.display.show_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("No draw has been performed yet. Run a lottery first.")
            return
        path = self.display.save_report(self.employees)
        print("Results and fairness report saved to: {}".format(path))

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
