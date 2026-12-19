"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""
import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_rule import LotteryRule
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils
from utils.text_utils import format_table

MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save results and fairness report (TXT)
0. Exit
"""


class App:
    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    # ----- main loop -----
    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness_report,
            "8": self.save_outputs,
        }
        try:
            while True:
                print(MENU_TEXT)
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

    # ----- handlers -----
    def import_employees(self):
        path = input("Enter the path of the CSV/TXT file: ").strip().strip('"').strip("'")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {count} employee(s) from {self.manager.source_file}.")
        print(self.manager.build_summary())

    def show_statistics(self):
        print(self.manager.build_summary())

    def preview_records(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import first.")
            return
        order = input("Sort by length of employment (asc/desc) [desc]: ").strip().lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid order, please enter 'asc' or 'desc'.")
            return
        print(self.manager.preview_text(order=order))

    def query_employee(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import first.")
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"Employee ID {employee_id} not found.")
            return
        headers = ["Name", "Employee ID", "Department", "Points", "Tenure (months)"]
        row = [[employee["name"], employee["employee_id"], employee["employee_id"][:2],
                employee["score"], employee["tenure"]]]
        print(format_table(headers, row))

    def configure_and_draw(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import first.")
            return
        rule = LotteryRule()
        confirmed = rule.configure_interactively(headcount=len(self.manager.employees))
        if not confirmed:
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.manager.employees, rule.to_engine_prizes())
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed. Use option 6 to view results.")

    def view_results(self):
        if not self.has_results:
            print("No draw results yet.")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self.has_results:
            print("No draw results yet.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self):
        if not self.has_results:
            print("No draw results yet.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {os.path.abspath(path)}")


def main():
    App().run()


if __name__ == "__main__":
    sys.exit(main())
