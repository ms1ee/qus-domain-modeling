"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    MAX_PRIZES,
    WEIGHT_RULE_EXPLANATION,
    WEIGHT_RULE_OPTIONS,
    RuleConfig,
    RuleConfigError,
)
from utils.console import format_employee_table  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU_TEXT = """
========= Cheng Qingdao District 1 Lottery System =========
1. Import employee list
2. Employee statistics
3. Preview / query employees
4. Configure lottery rules
5. Run lottery
6. View draw results
7. Show fairness report
8. Save results to TXT
0. Exit
"""


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_yes_no(prompt: str) -> bool:
    while True:
        answer = ask(f"{prompt} (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_int(prompt: str, minimum: int = None, maximum: int = None) -> int:
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("Please enter an integer.")
            continue
        if minimum is not None and value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Value must be at most {maximum}.")
            continue
        return value


class LotterySystem:
    """Interactive controller tying together all modules."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False

    def run(self) -> None:
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_menu,
            "4": self.configure_rules_menu,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    def _require_employees(self) -> bool:
        if not self.employee_manager.has_employees():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------ employees
    def import_employees(self) -> None:
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        try:
            records = self.employee_manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        print(f"Import successful: {len(records)} employee record(s).")
        self.employee_manager.print_summary()

    def show_statistics(self) -> None:
        if self._require_employees():
            self.employee_manager.print_summary()

    def preview_menu(self) -> None:
        if not self._require_employees():
            return
        print("1. Preview top 10 by tenure (ascending)")
        print("2. Preview top 10 by tenure (descending)")
        print("3. Query employee by ID")
        choice = ask("Select an option: ")
        if choice == "1":
            self.employee_manager.print_preview(ascending=True)
        elif choice == "2":
            self.employee_manager.print_preview(ascending=False)
        elif choice == "3":
            employee_id = ask("Enter employee ID: ")
            found = self.employee_manager.find_by_id(employee_id)
            if found is None:
                print(f"No employee found with ID {employee_id}.")
            else:
                for line in format_employee_table([found]):
                    print(line)
        else:
            print("Invalid option.")

    # ---------------------------------------------------------------- rules
    def configure_rules_menu(self) -> None:
        while True:
            print("\n--- Lottery Rule Configuration ---")
            if self.rules.is_empty():
                print("No prizes configured yet.")
            else:
                print(self.rules.build_summary())
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show weight rule explanation")
            print("5. Finish configuration")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                print(WEIGHT_RULE_EXPLANATION)
            elif choice == "5":
                return
            else:
                print("Invalid option.")

    def _add_prize(self) -> None:
        if self.rules.count() >= MAX_PRIZES:
            print(f"At most {MAX_PRIZES} prizes can be configured.")
            return
        name = ask("Prize name (must be unique): ")
        quantity = ask_int("Number of items (positive integer): ", minimum=1)
        print("Weight rule:")
        print("  1. Uniform weighting (equal)")
        print("  2. Points-based weighting (score)")
        print("  3. Tenure-based weighting (tenure)")
        rule_choice = ask_int("Select weight rule (1-3): ", minimum=1, maximum=3)
        weight_rule = ["equal", "score", "tenure"][rule_choice - 1]
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
            print(f"Prize '{name.strip()}' added.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self) -> None:
        if self.rules.is_empty():
            print("No prizes to remove.")
            return
        index = ask_int(f"Prize number to remove (1-{self.rules.count()}): ",
                        minimum=1, maximum=self.rules.count())
        removed = self.rules.remove_prize(index - 1)
        print(f"Removed prize '{removed['name']}'.")

    def _move_prize(self) -> None:
        if self.rules.count() < 2:
            print("At least two prizes are needed to change the order.")
            return
        size = self.rules.count()
        source = ask_int(f"Prize number to move (1-{size}): ", minimum=1, maximum=size)
        target = ask_int(f"New position (1-{size}): ", minimum=1, maximum=size)
        self.rules.move_prize(source - 1, target - 1)
        print("Prize order updated.")

    # ------------------------------------------------------------ lottery
    def run_lottery(self) -> None:
        if not self._require_employees():
            return
        if self.rules.is_empty():
            print("No prizes configured. Please configure lottery rules first (option 4).")
            return
        print(self.rules.build_summary())
        if not ask_yes_no("Confirm the rules and start the draw?"):
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(
            self.employee_manager.get_employees(), self.rules.get_prizes())
        self.display.set_results(results)
        self.has_results = True
        print()
        self.display.display_results()

    def view_results(self) -> None:
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_results()

    def show_fairness(self) -> None:
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        self.display.display_fairness_report(self.employee_manager.get_employees())

    def save_results(self) -> None:
        if not self.has_results:
            print("No draw results yet. Run the lottery first (option 5).")
            return
        path = self.display.save_report(self.employee_manager.get_employees())
        print(f"Results and fairness report saved to: {path}")


def main() -> None:
    LotterySystem().run()


if __name__ == "__main__":
    main()
