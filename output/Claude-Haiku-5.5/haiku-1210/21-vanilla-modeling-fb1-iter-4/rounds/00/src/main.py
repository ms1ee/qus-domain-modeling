"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save results to TXT file
0. Exit
"""


class LotteryApp:
    """Application controller that wires the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.display = ResultDisplay()
        self.last_employees = None

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._run_lottery,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye.")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option. Please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Imported {count} employee record(s) from {self.manager.source_file_path}.")
        print(self.manager.format_summary())

    def _show_summary(self):
        if not self.manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return
        print(self.manager.format_summary())

    def _preview(self):
        if not self.manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return
        order = input("Sort by length of employment: 'asc' or 'desc' [desc]: ").strip().lower()
        ascending = order == "asc"
        if order not in ("", "asc", "desc"):
            print("Unknown order, using descending.")
        records = self.manager.preview(ascending=ascending)
        print(f"Top {len(records)} record(s) sorted by length of employment ({'ascending' if ascending else 'descending'}):")
        print(EmployeeManager.format_records(records))

    def _query(self):
        if not self.manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return
        employee_id = input("Enter employee ID: ")
        record = self.manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id.strip()}'.")
            return
        print(EmployeeManager.format_records([record]))

    def _run_lottery(self):
        if not self.manager.is_loaded():
            print("Please import an employee list first (option 1).")
            return
        configurator = LotteryConfigurator()
        if not configurator.run_interactive():
            print("Lottery cancelled.")
            return

        employees = self.manager.get_employees()
        engine = LotteryEngine()
        results = engine.execute_lottery(employees, configurator.to_engine_prizes())

        self.last_employees = employees
        self.display.set_results(results)
        print()
        self.display.display_results()
        self.display.display_fairness_report(employees)
        print(
            f"Started: {engine.started_at:%Y-%m-%d %H:%M:%S} | "
            f"Completed: {engine.completed_at:%Y-%m-%d %H:%M:%S} | Algorithm: {engine.algorithm}"
        )

    def _view_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.last_employees)

    def _save_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.last_employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    if os.name == "nt":
        os.system("")  # Enables ANSI escape sequences in Windows terminals.
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
