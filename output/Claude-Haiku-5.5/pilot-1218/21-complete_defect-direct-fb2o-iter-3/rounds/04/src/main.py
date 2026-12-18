"""Entry point for the Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. Show employee list summary
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report (TXT)
 0. Exit
"""


class LotterySystem:
    """Command-line controller wiring all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.prizes = None
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_outputs,
        }
        while True:
            print(MENU)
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
            except (KeyboardInterrupt, EOFError):
                print("\nOperation interrupted.")
                break

    def import_list(self):
        path = input("Enter the employee list file path (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(str(exc))
            return
        print(f"Import successful: {len(employees)} employees loaded.")
        self.employee_manager.print_summary()

    def show_summary(self):
        self.employee_manager.print_summary()

    def preview(self):
        order = input("Sort order - [d] descending / [a] ascending (default d): ").strip().lower()
        self.employee_manager.preview(descending=(order != "a"))

    def query(self):
        employee_id = input("Enter employee ID: ").strip()
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        self.employee_manager.print_query_result(employee_id)

    def run_lottery(self):
        employees = self.employee_manager.employees
        if not employees:
            print("Please import an employee list first (option 1).")
            return
        prizes = self.rule_configurator.configure(len(employees))
        if prizes is None:
            return
        self.prizes = prizes
        print("\n=== Lottery Started ===")
        self.results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.results)
        print("\n=== Lottery Finished ===")
        self.display.display_results()

    def view_results(self):
        if not self.results:
            print("No draw results available. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.results:
            print("No draw results available. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if not self.results:
            print("No draw results available. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
