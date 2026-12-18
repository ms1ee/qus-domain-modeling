"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils
from utils.table_formatter import format_table

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    def __init__(self, input_func=input, output_func=print):
        self._input = input_func
        self._print = output_func
        self._file_utils = FileUtils()
        self._employees = EmployeeManager(self._file_utils)
        self._display = ResultDisplay(self._file_utils)
        self._has_results = False

    def run(self):
        handlers = {
            "1": self._import,
            "2": self._statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._draw,
            "6": self._view_results,
            "7": self._fairness,
            "8": self._save,
        }
        while True:
            self._print(MENU)
            choice = self._input("Select an option: ").strip()
            if choice == "0":
                self._print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                self._print("Invalid option.")
                continue
            try:
                handler()
            except (ValueError, OSError, RuntimeError) as exc:
                self._print(f"Error: {exc}")

    def _require_employees(self):
        if not self._employees.employees:
            self._print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_results(self):
        if not self._has_results:
            self._print("No draw results yet. Run a draw first.")
            return False
        return True

    def _import(self):
        path = self._input("Path to employee file (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            self._employees.import_file(path)
        except EmployeeImportError as exc:
            self._print(str(exc))
            self._print("Import terminated.")
            return
        except (OSError, ValueError) as exc:
            self._print(f"导入失败：{exc}")
            return
        self._employees.print_summary()

    def _statistics(self):
        if self._require_employees():
            self._employees.print_summary()

    def _preview(self):
        if not self._require_employees():
            return
        order = self._input("Sort by length of employment: [a]scending / [d]escending (default d): ").strip().lower()
        ascending = order in ("a", "asc", "ascending")
        rows = self._employees.preview("asc" if ascending else "desc")
        table = format_table(
            ["No.", "Name", "Employee ID", "Points", "Tenure (months)"],
            [[i, e["name"], e["employee_id"], e["score"], e["tenure"]]
             for i, e in enumerate(rows, start=1)],
        )
        self._print(table)

    def _query(self):
        if not self._require_employees():
            return
        employee_id = self._input("Employee ID: ").strip()
        employee = self._employees.find_by_id(employee_id)
        if employee is None:
            self._print(f"No employee found with ID {employee_id}.")
            return
        self._print(format_table(
            ["Name", "Employee ID", "Department", "Points", "Tenure (months)"],
            [[employee["name"], employee["employee_id"], employee["employee_id"][:2],
              employee["score"], employee["tenure"]]],
        ))

    def _draw(self):
        if not self._require_employees():
            return
        configurator = LotteryConfigurator(self._input, self._print)
        prizes = configurator.configure()
        if prizes is None:
            self._print("Draw cancelled.")
            return
        engine = LotteryEngine()
        results = engine.execute_lottery(self._employees.employees, prizes)
        self._display.set_results(results)
        self._has_results = True
        self._print("Draw completed.")
        self._display.display_results()

    def _view_results(self):
        if self._require_results():
            self._display.display_results()

    def _fairness(self):
        if self._require_results() and self._require_employees():
            self._display.display_fairness_report(self._employees.employees)

    def _save(self):
        if not (self._require_results() and self._require_employees()):
            return
        path = self._display.save_report(self._employees.employees)
        self._print(f"Results and fairness report saved to: {path}")


def enable_ansi_colors():
    """Enable ANSI escape handling on Windows terminals."""
    if os.name == "nt":
        os.system("")


def main():
    enable_ansi_colors()
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
