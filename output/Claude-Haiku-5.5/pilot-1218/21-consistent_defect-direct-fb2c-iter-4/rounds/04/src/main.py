"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
==================== Main Menu ====================
 1. Import employee list
 2. Show employee statistics
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery rules and run draw
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report to TXT
 0. Exit
===================================================
"""


class LotteryApp:
    """Interactive command-line controller tying all modules together."""

    def __init__(self):
        self._employee_manager = EmployeeManager()
        self._configurator = RuleConfigurator()
        self._engine = LotteryEngine()
        self._display = ResultDisplay()
        self._has_results = False

    def run(self):
        print("Cheng Qingdao District 1 Lottery System")
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if choice == "0":
                print("Goodbye.")
                break
            handlers = {
                "1": self._import_employees,
                "2": self._show_statistics,
                "3": self._show_preview,
                "4": self._query_employee,
                "5": self._run_lottery,
                "6": self._view_results,
                "7": self._show_fairness,
                "8": self._save_report,
            }
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except (EOFError, KeyboardInterrupt):
                print()
                break

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip()
        try:
            count = self._employee_manager.import_file(path)
            print(f"Import successful. {count} employee(s) loaded.")
        except EmployeeImportError as exc:
            print(exc)

    def _show_statistics(self):
        self._employee_manager.show_statistics()

    def _show_preview(self):
        order = input("Sort by length of employment: 1 = ascending, 2 = descending [1]: ").strip()
        self._employee_manager.show_preview(descending=(order == "2"))

    def _query_employee(self):
        employee_id = input("Enter employee ID: ").strip()
        self._employee_manager.show_query(employee_id)

    def _run_lottery(self):
        employees = self._employee_manager.employees
        if not employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        prizes = self._configurator.configure(len(employees))
        if prizes is None:
            print("Draw cancelled.")
            return
        print()
        print("Starting draw...")
        results = self._engine.execute_lottery(employees, prizes)
        self._display.set_results(results)
        self._has_results = True
        print()
        self._display.display_results()
        print()
        self._display.display_fairness_report(employees)

    def _view_results(self):
        if not self._has_results:
            print("No draw results yet. Please run a draw first.")
            return
        self._display.display_results()

    def _show_fairness(self):
        if not self._has_results:
            print("No draw results yet. Please run a draw first.")
            return
        self._display.display_fairness_report(self._employee_manager.employees)

    def _save_report(self):
        if not self._has_results:
            print("No draw results yet. Please run a draw first.")
            return
        path = self._display.save_report(self._employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
