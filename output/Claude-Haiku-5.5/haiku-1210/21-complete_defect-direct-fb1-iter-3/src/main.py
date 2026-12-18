"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line interface)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402
from utils.formatter import format_table  # noqa: E402


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Employee list summary
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. Fairness report
9. Save draw results and fairness report (TXT)
0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive command-line controller tying all modules together."""

    def __init__(self) -> None:
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.last_results = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _ask(prompt: str) -> str:
        try:
            return input(prompt)
        except EOFError:
            raise SystemExit(0)

    @property
    def employees(self):
        return self.employee_manager.employees

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query_employee,
            "5": self._configure_rules,
            "6": self._run_lottery,
            "7": self._view_results,
            "8": self._fairness_report,
            "9": self._save_outputs,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the program alive on unexpected errors
                print(f"Unexpected error: {exc}")

    # ------------------------------------------------------- employee actions
    def _import_employees(self) -> None:
        path = self._ask("Enter the path of the employee file (CSV/TXT): ").strip()
        path = path.strip('"').strip("'")
        if not path:
            print("No file path entered.")
            return
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"Import terminated: {exc}")
            return
        except (OSError, ValueError) as exc:
            print(f"Import terminated: {exc}")
            return
        print(f"Successfully imported {len(employees)} record(s).")
        self.employee_manager.print_summary()
        self.last_results = None
        self.display.set_results({})

    def _show_summary(self) -> None:
        if not self.employees:
            print("No employee list has been imported yet.")
            return
        self.employee_manager.print_summary()

    def _preview(self) -> None:
        if not self.employees:
            print("No employee list has been imported yet.")
            return
        order_choice = self._ask("Sort by length of employment: 1) ascending  2) descending [2]: ").strip()
        order = "asc" if order_choice == "1" else "desc"
        self.employee_manager.print_preview(order=order)

    def _query_employee(self) -> None:
        if not self.employees:
            print("No employee list has been imported yet.")
            return
        emp_id = self._ask("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(emp_id)
        if employee is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        self.employee_manager.print_employee(employee)

    # ------------------------------------------------------- rule configuration
    def _configure_rules(self) -> None:
        while True:
            print("\n-- Lottery Rule Configuration --")
            print("1. Add prize")
            print("2. View current rules")
            print("3. Adjust prize order")
            print("4. Remove prize")
            print("0. Back to main menu")
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                print(self.rule_config.format_summary())
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._remove_prize()
            else:
                print("Invalid option, please try again.")

    def _add_prize(self) -> None:
        if self.rule_config.is_full():
            print(f"Maximum of {RuleConfig.MAX_PRIZES} prizes already configured.")
            return
        name = self._ask("Prize name (must be unique): ")
        quantity_text = self._ask("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: number of items must be a positive integer.")
            return
        print("Weight calculation rule:")
        for key, rule in WEIGHT_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        rule_choice = self._ask("Select weight rule: ").strip()
        weight_rule = WEIGHT_CHOICES.get(rule_choice)
        if weight_rule is None:
            print("Error: invalid weight rule.")
            return
        duplicate_text = self._ask("Allow repeated wins for this prize? (y/n): ").strip().lower()
        allow_duplicate = duplicate_text in ("y", "yes")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize added.")

    def _reorder_prizes(self) -> None:
        if len(self.rule_config.prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        print(self.rule_config.format_summary())
        try:
            from_index = int(self._ask("Move prize number (from): ").strip())
            to_index = int(self._ask("To position (to): ").strip())
            self.rule_config.move_prize(from_index - 1, to_index - 1)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize order updated.")

    def _remove_prize(self) -> None:
        if not self.rule_config.prizes:
            print("No prizes configured.")
            return
        print(self.rule_config.format_summary())
        try:
            index = int(self._ask("Prize number to remove: ").strip())
            self.rule_config.remove_prize(index - 1)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print("Prize removed.")

    # ------------------------------------------------------------ draw actions
    def _run_lottery(self) -> None:
        if not self.employees:
            print("Please import an employee list first.")
            return
        if not self.rule_config.prizes:
            print("Please configure at least one prize first.")
            return
        print(self.rule_config.format_summary())
        confirm = self._ask("Confirm and start the draw? (y/n): ").strip().lower()
        if confirm not in ("y", "yes"):
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employees, self.rule_config.get_prizes())
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.last_results = results
        self.display.set_results(results)
        print("Draw completed.")

    def _view_results(self) -> None:
        if not self.last_results:
            print("No draw results available. Run the lottery first.")
            return
        self.display.display_results()

    def _fairness_report(self) -> None:
        if not self.last_results:
            print("No draw results available. Run the lottery first.")
            return
        self.display.display_fairness_report(self.employees)

    def _save_outputs(self) -> None:
        if not self.last_results:
            print("No draw results available. Run the lottery first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Draw results and fairness report saved to: {path}")


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except KeyboardInterrupt:
        print("\nExiting.")


if __name__ == "__main__":
    main()
