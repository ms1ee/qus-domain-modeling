"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line interface)."""

import os
import sys

# Allow running as `python src/main.py` from any working directory.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import prompt, prompt_int, prompt_yes_no, print_header  # noqa: E402


class LotteryApp:
    """Main interactive application controller."""

    MENU_ITEMS = [
        ("1", "Import employee list (CSV/TXT)"),
        ("2", "Show summary statistics"),
        ("3", "Preview records (top 10 by length of employment)"),
        ("4", "Query employee by ID"),
        ("5", "Configure lottery rules and run draw"),
        ("6", "View draw results"),
        ("7", "Show fairness report"),
        ("8", "Save results to TXT file"),
        ("0", "Exit"),
    ]

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False
        self.handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }

    # ------------------------------------------------------------------ helpers
    def _print_menu(self):
        print()
        for key, label in self.MENU_ITEMS:
            print(f"  {key}. {label}")

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("Please import an employee list first (option 1).")
            return False
        return True

    def _employee_dicts(self) -> list:
        return [e.to_dict() for e in self.employee_manager.employees]

    # ----------------------------------------------------------------- handlers
    def import_list(self):
        print_header("Import Employee List")
        path = prompt("Enter the path of the CSV/TXT file: ").strip('"').strip()
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            print("Import terminated.")
            return
        print(f"Imported {count} employee record(s) from {path}.")
        self.employee_manager.print_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        print_header("Summary Statistics")
        self.employee_manager.print_summary()

    def preview_records(self):
        if not self._require_employees():
            return
        print_header("Preview Records")
        print("  1. Length of employment ascending")
        print("  2. Length of employment descending")
        order = "asc" if prompt_int("Select sort order [1-2]: ", 1, 2) == 1 else "desc"
        self.employee_manager.print_preview(order)

    def query_employee(self):
        if not self._require_employees():
            return
        print_header("Query Employee")
        employee_id = prompt("Enter employee ID: ")
        self.employee_manager.print_query(employee_id)

    def run_draw(self):
        if not self._require_employees():
            return
        print_header("Lottery Rule Configuration")
        prizes = self.configurator.run()
        if not prizes:
            print("Lottery configuration cancelled. No draw was performed.")
            return

        print_header("Lottery Draw")
        results = self.engine.execute_lottery(
            self._employee_dicts(),
            [prize.to_dict() for prize in prizes],
        )
        self.display.set_results(results)
        self.has_draw = True

        print_header("Draw Results")
        self.display.display_results()
        self.display.display_fairness_report(self._employee_dicts())

        if prompt_yes_no("Save results to a TXT file now? (y/n): "):
            self._save()

    def view_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        print_header("Draw Results")
        self.display.display_results()

    def show_fairness(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self._employee_dicts())

    def save_results(self):
        if not self.has_draw:
            print("No draw has been performed yet.")
            return
        self._save()

    def _save(self):
        path = self.display.save_report(self._employee_dicts())
        print(f"Results and fairness report saved to: {path}")

    # --------------------------------------------------------------------- loop
    def run(self):
        print_header("Cheng Qingdao District 1 Lottery System")
        while True:
            self._print_menu()
            choice = prompt("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = self.handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            handler()


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
