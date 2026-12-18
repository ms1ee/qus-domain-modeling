"""Entry point of the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager, format_employee_rows
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
 1. Import employee list
 2. Show import summary
 3. Preview employees (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery rules and start draw
 6. View draw results
 7. View fairness report
 8. Save results and fairness report (TXT)
 0. Exit
=============================================================="""


class LotterySystem:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        print("Welcome to the Cheng Qingdao District 1 Lottery System.")
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handlers = {
                "1": self.import_employees,
                "2": self.show_summary,
                "3": self.preview_employees,
                "4": self.query_employee,
                "5": self.configure_and_draw,
                "6": self.view_results,
                "7": self.view_fairness_report,
                "8": self.save_report,
            }
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except EmployeeImportError as exc:
                print(exc)
            except ValueError as exc:
                print(f"Error: {exc}")

    def import_employees(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
        count = self.employee_manager.import_file(path)
        print(f"Import successful: {count} employee(s) loaded.")

    def show_summary(self):
        print(self.employee_manager.format_summary())

    def preview_employees(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        order = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip()
        ascending = order != "2"
        rows = self.employee_manager.preview(ascending=ascending, limit=10)
        print(format_employee_rows(rows))

    def query_employee(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        employee_id = input("Enter employee ID: ").strip()
        found = self.employee_manager.find_by_id(employee_id)
        if found is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(format_employee_rows([found]))

    def configure_and_draw(self):
        if not self.employee_manager.employees:
            print("Please import an employee list first.")
            return
        if self.configurator.configure_interactively():
            self.run_draw()
        else:
            print("Configuration not confirmed; the draw was not started.")

    def run_draw(self):
        employees = self.employee_manager.employees
        prizes = self.configurator.build_prize_list()
        print("\n=== Draw started ===")
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n=== Draw completed ===")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_report(self):
        if not self.has_results:
            print("No draw results yet. Run a draw first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape codes in Windows terminals
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
