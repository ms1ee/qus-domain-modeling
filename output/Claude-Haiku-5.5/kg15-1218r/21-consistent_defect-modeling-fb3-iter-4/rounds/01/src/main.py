"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime  # noqa: E402

from modules.employee_list import (  # noqa: E402
    EmployeeImportError,
    EmployeeList,
)
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import ask_yes_no, enable_ansi_colors  # noqa: E402


MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. Import employee list
 2. View list statistics
 3. Preview records (top 10 by length of employment)
 4. Query employee by ID
 5. Configure lottery rules and draw
 6. View draw results
 7. Show fairness report
 8. Save results to TXT file
 0. Exit
"""


class LotteryApp:
    """Coordinates the menu-driven workflow of the lottery system."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.engine.progress_listener = self._print_progress
        self.display = ResultDisplay()
        self.has_draw = False

    @staticmethod
    def _print_progress(message):
        print(message, flush=True)

    # ----- Employee list management -------------------------------------

    def import_employees(self):
        path = input("Enter the path of the employee list file (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path entered.")
            return
        try:
            employees = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        except FileNotFoundError as exc:
            print(f"导入失败：{exc}")
            return
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {len(employees)} employee record(s) from '{self.employee_list.source_file_name}'.")
        self.show_statistics()

    def _require_list(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def show_statistics(self):
        if not self._require_list():
            return
        stats = self.employee_list.statistics()
        print("\n--- List Statistics ---")
        print(f"Total people: {stats['total_people']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for row in stats["departments"]:
            print(f"  {row['department']}: {row['headcount']} ({row['proportion'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['average_points']:.2f}")

    def preview_records(self):
        if not self._require_list():
            return
        order = input("Sort by length of employment: [a] ascending / [d] descending (default a): ").strip().lower()
        descending = order == "d"
        rows = self.employee_list.preview(descending=descending)
        print(f"\n--- Preview (top {len(rows)} by length of employment, {'descending' if descending else 'ascending'}) ---")
        self._print_employee_table(rows)

    def query_employee(self):
        if not self._require_list():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_list.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("\n--- Employee Record ---")
        self._print_employee_table([employee])

    @staticmethod
    def _print_employee_table(rows):
        print(f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<5} {'Points':>7} {'Tenure(m)':>10}")
        for idx, emp in enumerate(rows, start=1):
            print(
                f"{idx:>4}  {emp['name']:<12} {emp['employee_id']:<12} "
                f"{emp['employee_id'][:2]:<5} {emp['score']:>7} {emp['tenure']:>10}"
            )

    # ----- Lottery configuration and draw -------------------------------

    def configure_and_draw(self):
        if not self._require_list():
            return
        configurator = LotteryConfigurator()
        if not configurator.configure_interactively():
            print("Lottery configuration cancelled.")
            return
        prizes = [dict(prize) for prize in configurator.prizes]
        print("\nStarting draw...")
        try:
            results = self.engine.execute_lottery(self.employee_list.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        for message in self.engine.messages:
            print(f"Notice: {message}")
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.employee_list.employees)

    def view_results(self):
        if not self.has_draw:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self._require_list():
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw results to save. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results and fairness report saved to: {path}")

    # ----- Main loop -----------------------------------------------------

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()


def main():
    enable_ansi_colors()
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
