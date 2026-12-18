"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. View statistics
 3. Preview employees (top 10 by length of employment)
 4. Query employee by ID
 5. Configure prizes and run draw
 6. View draw results
 7. Show fairness report
 8. Save results to TXT file
 0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None
        self.prizes = None

    def run(self):
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            try:
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.manager.print_summary()
                elif choice == "3":
                    self.preview()
                elif choice == "4":
                    self.query()
                elif choice == "5":
                    self.run_draw()
                elif choice == "6":
                    self.view_results()
                elif choice == "7":
                    self.show_fairness()
                elif choice == "8":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
            except ValueError as exc:
                print(f"错误：{exc}")
                print(f"Error: {exc}")

    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            self.manager.import_file(path)
        except ValueError as exc:
            print(f"错误：{exc}")
            print("Import terminated.")
            return
        self.results = None
        self.prizes = None
        self.display.set_results({})

    def preview(self):
        if not self._require_data():
            return
        order = input("Sort order - 'desc' or 'asc' (default desc): ").strip().lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        self.manager.preview(order=order)

    def query(self):
        if not self._require_data():
            return
        employee_id = input("Enter employee ID: ").strip()
        record = self.manager.query(employee_id)
        if record is None:
            print("No employee found with this ID.")
            return
        print(
            f"Name: {record['name']}, Employee ID: {record['employee_id']}, "
            f"Dept: {record['employee_id'][:2]}, Points: {record['score']}, "
            f"Tenure (months): {record['tenure']}"
        )

    def run_draw(self):
        if not self._require_data():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if prizes is None:
            return
        employees = self.manager.employees
        results = self.engine.execute_lottery(employees, prizes)
        self.results = results
        self.prizes = prizes
        self.display.set_results(results)
        print()
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.set_results(self.results)
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.set_results(self.results)
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results to save. Please run a draw first.")
            return
        self.display.set_results(self.results)
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")

    def _require_data(self):
        if not self.manager.has_data():
            print("No employee data loaded. Please import an employee list first.")
            return False
        return True


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
