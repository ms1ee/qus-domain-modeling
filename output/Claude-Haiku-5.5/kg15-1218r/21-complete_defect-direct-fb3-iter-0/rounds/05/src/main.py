"""Entry point: Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


MENU = """
==================== Cheng Qingdao District 1 Lottery System ====================
 1. Import employee list
 2. Employee statistics
 3. Preview (top 10 by length of employment)
 4. Query employee by ID
 5. Configure prizes and run draw
 6. View draw results
 7. View fairness report
 8. Save draw results and fairness report (TXT)
 0. Exit
=================================================================================
"""


class LotterySystem:
    """Command-line controller wiring all modules together."""

    def __init__(self) -> None:
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self) -> None:
        handlers = {
            "1": self._import_list,
            "2": self.employee_manager.show_statistics,
            "3": self._preview,
            "4": self._query,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_report,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _import_list(self) -> None:
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"')
        if not path:
            print("No file path entered.")
            return
        self.employee_manager.import_file(path)

    def _preview(self) -> None:
        order = input("Sort order - 1) ascending  2) descending: ").strip()
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        self.employee_manager.preview(descending=(order == "2"))

    def _query(self) -> None:
        employee_id = input("Enter employee ID: ").strip()
        if not employee_id:
            print("Employee ID cannot be empty.")
            return
        self.employee_manager.query(employee_id)

    def _run_draw(self) -> None:
        employees = self.employee_manager.employees
        if not employees:
            print("Please import an employee list first (option 1).")
            return

        prizes = self.rule_config.configure()
        if not prizes:
            print("No prizes configured.")
            return

        self.rule_config.summarize(prizes)
        if self._confirm("Adjust prize order? (y/n): "):
            prizes = self.rule_config.reorder(prizes)
            self.rule_config.summarize(prizes)

        if not self._confirm("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        print("\nDraw finished.\n")
        self.display.display_results()

    def _view_results(self) -> None:
        if not self.display.has_results():
            print("No draw results yet. Run a draw first (option 5).")
            return
        self.display.display_results()

    def _view_fairness(self) -> None:
        if not self.employee_manager.employees:
            print("Please import an employee list first (option 1).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_report(self) -> None:
        if not self.display.has_results():
            print("No draw results yet. Run a draw first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")

    @staticmethod
    def _confirm(prompt: str) -> bool:
        while True:
            text = input(prompt).strip().lower()
            if text in ("y", "yes"):
                return True
            if text in ("n", "no"):
                return False
            print("Please enter y or n.")


def main() -> None:
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
