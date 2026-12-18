"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
 1. Import employee list
 2. Show employee statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure rules and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results to TXT
 0. Exit
"""


class LotterySystem:
    """Application controller tying all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = []

    def run(self) -> None:
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._import_employees()
            elif choice == "2":
                self._show_statistics()
            elif choice == "3":
                self._preview()
            elif choice == "4":
                self._query()
            elif choice == "5":
                self._run_draw()
            elif choice == "6":
                self.display.display_results()
            elif choice == "7":
                self._show_fairness()
            elif choice == "8":
                self._save_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    def _require_employees(self) -> bool:
        if not self.manager.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _import_employees(self) -> None:
        path = input("Enter employee file path (CSV/TXT): ").strip().strip('"')
        try:
            self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Imported {len(self.manager.employees)} employee(s).")
        self.manager.print_summary()

    def _show_statistics(self) -> None:
        if self._require_employees():
            self.manager.print_summary()

    def _preview(self) -> None:
        if not self._require_employees():
            return
        order = input("Sort order - (a)scending or (d)escending [d]: ").strip().lower()
        self.manager.print_preview(descending=(order != "a"))

    def _query(self) -> None:
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        self.manager.print_query(employee_id)

    def _run_draw(self) -> None:
        if not self._require_employees():
            return
        prizes = self.configurator.configure_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.configurator.show_summary(prizes, len(self.manager.employees))
        if self.configurator.confirm("Adjust prize order before drawing? (y/n): "):
            prizes = self.configurator.adjust_order(prizes)
        if not self.configurator.confirm("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return

        self.prizes = prizes
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def _show_fairness(self) -> None:
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self) -> None:
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main() -> None:
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
