"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Allow running as `python src/main.py` as well as `python -m main` from src/.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee list summary
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. Show fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ----- helpers -------------------------------------------------------
    def _ensure_loaded(self):
        if not self.manager.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ----- actions -------------------------------------------------------
    def import_list(self):
        path = input("Enter the path of the CSV/TXT employee file: ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as error:
            print(f"Import terminated: {error}")
            return
        print(f"Imported {count} records from {path}.")
        self.manager.print_summary()

    def show_summary(self):
        if self._ensure_loaded():
            self.manager.print_summary()

    def preview(self):
        if not self._ensure_loaded():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending [2]: ").strip()
        descending = choice != "1"
        self.manager.preview(descending=descending)

    def query(self):
        if not self._ensure_loaded():
            return
        employee_id = input("Enter employee ID: ").strip()
        self.manager.print_query_result(employee_id)

    def run_lottery(self):
        if not self._ensure_loaded():
            return
        prizes = self.configurator.configure()
        if prizes is None:
            print("Draw cancelled by user.")
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print()
        self.display.show_results()
        self.display.display_fairness_report(self.manager.employees)
        if self.engine.incomplete_prizes:
            print("Prizes with terminated draws: " + ", ".join(self.engine.incomplete_prizes))

    def view_results(self):
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.show_results()

    def view_fairness(self):
        if not self._ensure_loaded():
            return
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self._ensure_loaded():
            return
        if not self.has_results:
            print("No draw results to save. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results and fairness report saved to: {path}")

    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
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
            try:
                action()
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            except Exception as error:  # keep the interactive session alive
                print(f"Unexpected error: {error}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
