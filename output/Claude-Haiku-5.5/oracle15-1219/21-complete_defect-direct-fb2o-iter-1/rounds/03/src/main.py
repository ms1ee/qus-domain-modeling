"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
 1. Import employee list
 2. Show employee statistics
 3. Preview employees (top 10 by tenure)
 4. Query employee by ID
 5. Configure prizes and run lottery
 6. View draw results
 7. Show fairness report
 8. Save results and fairness report (TXT)
 0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = {}
        self.has_draw = False

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _employees(self):
        return self.employee_manager.employees

    def _require_employees(self):
        if not self._employees():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_draw(self):
        if not self.has_draw:
            print("No draw results yet. Please run the lottery first (option 5).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._ask("Enter path of the employee file (CSV/TXT): ")
        if not path:
            print("No path entered.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"[错误] {exc}")
            return
        print(f"Imported {count} employee record(s) successfully.")
        self.show_statistics()

    def show_statistics(self):
        if not self._require_employees():
            return
        self.employee_manager.show_statistics()

    def preview(self):
        if not self._require_employees():
            return
        order = self._ask("Sort order - (a)scending or (d)escending by tenure [a/d]: ").lower()
        descending = order.startswith("d")
        self.employee_manager.show_preview(descending=descending)

    def query(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        self.employee_manager.show_query(employee_id)

    def run_lottery(self):
        if not self._require_employees():
            return
        rule_config = RuleConfig()
        confirmed = rule_config.configure_interactive(input_func=self._ask)
        if not confirmed:
            print("Lottery cancelled.")
            return
        print()
        print("Starting draw...")
        try:
            self.results = self.engine.execute_lottery(self._employees(), rule_config.get_prizes())
        except ValueError as exc:
            print(f"[错误] {exc}")
            return
        self.display.set_results(self.results)
        self.has_draw = True
        print("Draw completed.")

    def view_results(self):
        if not self._require_draw():
            return
        self.display.show_results(colored=True)

    def show_fairness(self):
        if not self._require_draw():
            return
        self.display.display_fairness_report(self._employees())

    def save_results(self):
        if not self._require_draw():
            return
        path = self.display.save_report(self._employees())
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except (EOFError, KeyboardInterrupt):
                print("\nOperation interrupted.")
            except Exception as exc:  # keep the CLI alive on unexpected errors
                print(f"[错误] Unexpected error: {exc}")


def main():
    LotteryApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
