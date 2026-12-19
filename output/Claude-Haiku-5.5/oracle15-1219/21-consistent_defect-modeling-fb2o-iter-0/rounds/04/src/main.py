"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, ImportFailure  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
 1. Import employee list
 2. Show employee list summary
 3. Preview top 10 by length of employment
 4. Query employee by ID
 5. Configure rules and run draw
 6. View draw results
 7. View fairness report
 8. Save results and report to TXT
 0. Exit
"""


class LotterySystem:
    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the menu alive on unexpected errors
                print(f"Error: {exc}")

    def _require_employees(self):
        if not self.employee_manager.has_data():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _require_results(self):
        if not self.has_results:
            print("No draw results yet. Please run a draw first.")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the employee list (CSV/TXT): ").strip().strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except ImportFailure as exc:
            print(exc)
            return
        print(f"Import successful: {count} employee(s) loaded from {self.employee_manager.source_file_name}.")
        self.employee_manager.display_statistics()

    def show_statistics(self):
        if self._require_employees():
            self.employee_manager.display_statistics()

    def preview(self):
        if not self._require_employees():
            return
        choice = input("Sort by length of employment: 1) Ascending  2) Descending: ").strip()
        if choice not in ("1", "2"):
            print("Invalid choice.")
            return
        self.employee_manager.display_preview(descending=(choice == "2"))

    def query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.employee_manager.query_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print("=== Employee Details ===")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {emp['employee_id'][:2]}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment: {emp['tenure']} month(s)")

    def run_draw(self):
        if not self._require_employees():
            return
        confirmed = self.configurator.configure_interactively(input, print)
        if not confirmed:
            print("Draw cancelled.")
            return
        prizes = self.configurator.get_prizes()
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n=== Draw Completed ===")
        self.display.display_results()

    def view_results(self):
        if self._require_results():
            self.display.display_results()

    def view_fairness(self):
        if self._require_results() and self._require_employees():
            self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not (self._require_results() and self._require_employees()):
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
