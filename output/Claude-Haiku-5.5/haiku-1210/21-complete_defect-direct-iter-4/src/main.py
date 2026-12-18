"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""
import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.console import ask, enable_ansi_colors  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU_TEXT = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
 1. Import employee list
 2. Employee statistics summary
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report (TXT)
 0. Exit
==========================================
"""


class LotteryApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_draw = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        enable_ansi_colors()
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def import_employees(self):
        path = ask("Path to employee list file (CSV/TXT): ")
        path = path.strip().strip('"').strip("'")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            print("导入已终止，员工名单未发生变化。")
            return
        print(f"导入成功，共导入 {count} 名员工。")
        self.employee_manager.print_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = ask("Sort by length of employment: (a)scending or (d)escending? [a/d]: ").lower()
        descending = order in ("d", "desc", "descending")
        self.employee_manager.preview(descending=descending)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
        else:
            self.employee_manager.print_employee(employee)

    def run_lottery(self):
        if not self._require_employees():
            return
        prizes = self.rule_configurator.configure()
        if not prizes:
            print("No prizes configured. Draw cancelled.")
            return
        if not self.rule_configurator.review_and_confirm(len(self.employees)):
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employees, prizes)
        except ValueError as exc:
            print(f"Invalid lottery configuration: {exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.has_draw:
            print("No draw results available. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("Note: no draw has been performed yet; the file will state that no results exist.")
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
