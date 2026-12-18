"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. Import employee list
 2. Show employee statistics
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure lottery rules and run draw
 6. View draw results
 7. Show fairness report
 8. Save results and report to TXT
 0. Exit
"""


class LotteryApp:
    """Interactive controller tying all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nOperation cancelled.")

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"Import successful: {len(employees)} employees loaded.")
        self.employee_manager.print_statistics()

    def _show_statistics(self):
        if not self.employees:
            print("Please import the employee list first.")
            return
        self.employee_manager.print_statistics()

    def _preview(self):
        if not self.employees:
            print("Please import the employee list first.")
            return
        order = input("Sort by tenure: [a]scending or [d]escending (default d): ").strip().lower()
        ascending = order.startswith("a")
        self.employee_manager.print_preview(ascending=ascending)

    def _query(self):
        if not self.employees:
            print("Please import the employee list first.")
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(
            f"Name: {employee['name']} | ID: {employee['employee_id']} | "
            f"Department: {employee['employee_id'][:2]} | "
            f"Points: {employee['score']} | Tenure (months): {employee['tenure']}"
        )

    def _configure_and_draw(self):
        if not self.employees:
            print("Please import the employee list first.")
            return
        confirmed = self.configurator.interactive_configure(len(self.employees))
        if not confirmed:
            print("Configuration cancelled. No draw was performed.")
            return
        results = self.engine.execute_lottery(self.employees, self.configurator.prizes)
        self.results = results
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results()

    def _view_results(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_results()

    def _show_fairness(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employees)

    def _save(self):
        if self.results is None:
            print("No draw results available. Please run a draw first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
