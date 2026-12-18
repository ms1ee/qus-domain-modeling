"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import EmployeeManager, ImportFailure  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import enable_ansi, format_table  # noqa: E402


MENU = """
==================== MENU ====================
1. Import employee list
2. Employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and draw
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
==============================================
"""


class LotteryApp:
    """Interactive command-line controller tying all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Menu actions
    # ------------------------------------------------------------------ #
    def import_list(self):
        path = input("Path to employee file (CSV/TXT): ").strip().strip('"').strip("'")
        if not path:
            print("No file path given.")
            return
        try:
            count = self.manager.import_from_file(path)
        except ImportFailure as exc:
            print(f"导入失败: {exc}")
            print("Import terminated. The previously loaded list (if any) is unchanged.")
            return
        except (OSError, ValueError) as exc:
            print(f"Import failed: {exc}")
            return
        print(f"Successfully imported {count} employee record(s).")
        self.manager.print_statistics()

    def show_statistics(self):
        if not self._ensure_employees():
            return
        self.manager.print_statistics()

    def preview(self):
        if not self._ensure_employees():
            return
        order = input("Sort by length of employment (asc/desc, default asc): ").strip().lower() or "asc"
        if order not in ("asc", "desc"):
            print("Invalid order. Please enter 'asc' or 'desc'.")
            return
        self.manager.print_preview(order)

    def query(self):
        if not self._ensure_employees():
            return
        employee_id = input("Employee ID: ").strip()
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        record = self.manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID {employee_id}.")
            return
        headers = ["Name", "Employee ID", "Department", "Points", "Tenure (months)"]
        row = [(record["name"], record["employee_id"], EmployeeManager.get_department(record["employee_id"]),
                record["score"], record["tenure"])]
        print(format_table(headers, row))

    def configure_and_draw(self):
        if not self._ensure_employees():
            return
        rules = RuleConfig()
        if not rules.configure_interactively():
            print("Draw cancelled.")
            return
        prizes = rules.prizes
        print("\nStarting draw...\n")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.\n")
        self.display.display_results()

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_results:
            print("No draw results yet. Please run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _ensure_employees(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        enable_ansi()
        print("=== Cheng Qingdao District 1 Lottery System ===")
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")


def main():
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
