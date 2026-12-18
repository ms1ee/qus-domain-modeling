"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

# Allow running as `python src/main.py` or `python -m main` from within src/.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import ask, ask_choice, ask_yes_no, print_header  # noqa: E402


class LotteryApp:
    """Interactive command-line application wiring all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = LotteryConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = None
        self.has_results = False

    # ------------------------------------------------------------------ #
    # Menu
    # ------------------------------------------------------------------ #
    def run(self):
        print_header("Cheng Qingdao District 1 Lottery System")
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview_records,
            "4": self._query_employee,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            self._print_menu()
            choice = ask("Select an option: ")
            if choice in ("0", "q", "Q", "exit"):
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    @staticmethod
    def _print_menu():
        print("\n" + "-" * 50)
        print("1. Import employee list")
        print("2. Show import statistics")
        print("3. Preview records (top 10 by length of employment)")
        print("4. Query employee by ID")
        print("5. Configure lottery rules and draw")
        print("6. View draw results")
        print("7. View fairness report")
        print("8. Save results to TXT file")
        print("0. Exit")
        print("-" * 50)

    def _require_employees(self):
        if not self.employee_manager.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Employee list actions
    # ------------------------------------------------------------------ #
    def _import_employees(self):
        path = ask("Enter the path of the employee list file (CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as error:
            print(f"错误：{error}。导入已终止。")
            return
        print(f"Successfully imported {count} employee record(s).")
        self.employee_manager.print_summary()

    def _show_statistics(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def _preview_records(self):
        if not self._require_employees():
            return
        order = ask_choice(
            "Sort by length of employment: (a) ascending / (d) descending: ",
            {"a": "asc", "d": "desc"},
        )
        self.employee_manager.print_preview(order)

    def _query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        self.employee_manager.print_query(employee_id)

    # ------------------------------------------------------------------ #
    # Lottery actions
    # ------------------------------------------------------------------ #
    def _configure_and_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            return
        self.prizes = prizes
        if not ask_yes_no("Start the draw now?", default=True):
            print("Draw cancelled. Configuration is kept for this session.")
            return

        employees = self.employee_manager.employees
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def _view_results(self):
        if not self.has_results:
            print("No draw results available yet.")
            return
        self.display.display_results()

    def _view_fairness(self):
        if not self.has_results:
            print("No draw results available yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if not self.has_results:
            print("No draw results available yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
