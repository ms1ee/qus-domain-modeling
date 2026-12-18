"""Entry point for the Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show employee summary statistics
 3. Preview top 10 records (by length of employment)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. View fairness report
 8. Save draw results and fairness report (TXT)
 0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        try:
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
                handler()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def import_list(self):
        path = input("Enter the employee list file path (CSV/TXT): ").strip()
        path = path.strip('"').strip("'")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Imported {count} records from {self.manager.source_file_name}.")
        self.manager.print_summary()

    def show_summary(self):
        if self._require_employees():
            self.manager.print_summary()

    def preview(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure: 1) ascending  2) descending [2]: ").strip()
        self.manager.preview(descending=(order != "1"))

    def query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID: {employee_id}")
        else:
            self.manager.print_employee(employee)

    def run_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Draw cancelled.")
            return
        print("\nStarting lottery draw...")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        self.display.display_results()
        print("\nLottery draw completed.")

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
        print(f"Draw results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
