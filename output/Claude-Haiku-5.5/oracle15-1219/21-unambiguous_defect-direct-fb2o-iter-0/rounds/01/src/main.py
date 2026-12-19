"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportValidationError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU_ITEMS = [
    ("1", "Import employee list"),
    ("2", "Show summary statistics"),
    ("3", "Preview records (top 10 by length of employment)"),
    ("4", "Query employee by ID"),
    ("5", "Configure prizes and run lottery"),
    ("6", "View draw results"),
    ("7", "Show fairness report"),
    ("8", "Save draw results and fairness report (TXT)"),
    ("0", "Exit"),
]


class LotteryApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.employees = []
        self.results = None

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print("=" * 60)
        print("Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            self._print_menu()
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            print()

    @staticmethod
    def _print_menu():
        print("\n--- Main Menu ---")
        for key, label in MENU_ITEMS:
            print(f"  {key}. {label}")

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Menu actions
    # ------------------------------------------------------------------ #
    def import_list(self):
        path = input("Path to employee file (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            employees = self.employee_manager.import_file(path)
        except ImportValidationError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        self.employees = employees
        self.results = None
        print(f"Successfully imported {len(employees)} employee record(s).")
        self.employee_manager.print_summary(self.employees)

    def show_summary(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary(self.employees)

    def preview_records(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1) descending  2) ascending [1]: ").strip()
        descending = order != "2"
        self.employee_manager.preview(self.employees, descending=descending)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.query_by_id(self.employees, employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        self.employee_manager.print_employee_detail(employee)

    def run_lottery(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator(len(self.employees))
        prizes = configurator.configure()
        if not prizes:
            return
        print("\nStarting the draw...")
        self.results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(self.results)
        print()
        self.display.display_results()
        self.display.display_fairness_report(self.employees)

    def view_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.set_results(self.results)
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.set_results(self.results)
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results to save. Run the lottery first.")
            return
        self.display.set_results(self.results)
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
