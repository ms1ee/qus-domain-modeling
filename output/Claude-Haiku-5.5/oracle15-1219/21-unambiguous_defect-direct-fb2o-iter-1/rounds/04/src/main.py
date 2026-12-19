"""Command-line entry point for the Cheng Qingdao District 1 Lottery System.

Run with:  python src/main.py
"""

import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview records (sorted by length of employment)
4. Query employee by ID
5. Configure prizes and run draw
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive menu-driven application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results = None

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _ask_yes_no(self, prompt: str) -> bool:
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter 'y' or 'n'.")

    # ------------------------------------------------------------------
    # Menu actions
    # ------------------------------------------------------------------
    def import_employees(self) -> None:
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        if not path:
            print("No file path provided.")
            return
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            print("导入已终止。")
            return
        print(f"Successfully imported {len(employees)} employee record(s).")
        print()
        print(self.employee_manager.format_statistics())

    def show_statistics(self) -> None:
        if not self._require_employees():
            return
        print(self.employee_manager.format_statistics())

    def preview_records(self) -> None:
        if not self._require_employees():
            return
        order_input = self._ask("Sort order: a = ascending, d = descending [d]: ").lower()
        order = "asc" if order_input == "a" else "desc"
        records = self.employee_manager.preview(order=order, limit=10)
        label = "ascending" if order == "asc" else "descending"
        print(f"Top {len(records)} record(s) by length of employment ({label}):")
        print(self.employee_manager.format_table(records))

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        emp_id = self._ask("Enter employee ID: ")
        record = self.employee_manager.find_by_id(emp_id)
        if record is None:
            print("No employee found with that ID.")
            return
        print(self.employee_manager.format_table([record]))

    def run_draw(self) -> None:
        if not self._require_employees():
            return
        if not self.rule_config.interactive_configure(input_func=self._ask):
            print("Draw cancelled: no prizes configured.")
            return

        print()
        print(self.rule_config.summary())
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        print()
        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rule_config.get_prizes(),
        )
        self.results = results
        self.display.set_results(results)
        print()
        print("Draw completed.")
        self.display.show_results()

    def view_results(self) -> None:
        if not self.results:
            print("No draw results available. Please run a draw first.")
            return
        self.display.show_results()

    def show_fairness(self) -> None:
        if not self._require_results():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self) -> None:
        if not self._require_results():
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {os.path.abspath(path)}")

    # ------------------------------------------------------------------
    # Guards
    # ------------------------------------------------------------------
    def _require_employees(self) -> bool:
        if not self.employee_manager.has_data():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_results(self) -> bool:
        if not self.results:
            print("No draw results available. Please run a draw first (option 5).")
            return False
        return True

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()


def main() -> int:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
