#!/usr/bin/env python3
"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS, MAX_PRIZES  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MAIN_MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
==============================================================
"""


def ask(prompt):
    """Read a stripped line from standard input."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def ask_yes_no(prompt):
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def ask_int(prompt, minimum, maximum):
    """Ask for an integer within [minimum, maximum] until valid."""
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("Please enter an integer.")
            continue
        if minimum <= value <= maximum:
            return value
        print(f"Please enter a value between {minimum} and {maximum}.")


class LotteryApp:
    """Interactive controller wiring all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    # ------------------------------------------------------------------ main loop
    def run(self):
        handlers = {
            "1": self._menu_import,
            "2": self._menu_summary,
            "3": self._menu_preview,
            "4": self._menu_query,
            "5": self._menu_configure_and_draw,
            "6": self._menu_view_results,
            "7": self._menu_fairness,
            "8": self._menu_save,
        }
        while True:
            print(MAIN_MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------------ employee menus
    def _menu_import(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ")
        if not path:
            print("No file path entered.")
            return
        try:
            self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        print(f"Import successful: {len(self.manager.employees)} employee(s) loaded.")
        self.manager.print_summary()

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee data loaded. Please import an employee list first.")
            return False
        return True

    def _menu_summary(self):
        if self._require_employees():
            self.manager.print_summary()

    def _menu_preview(self):
        if not self._require_employees():
            return
        order = ask_int("Sort by length of employment: 1) Descending  2) Ascending: ", 1, 2)
        records = self.manager.preview(descending=(order == 1))
        print(f"\nTop {len(records)} record(s) sorted by length of employment "
              f"({'descending' if order == 1 else 'ascending'}):")
        for line in self.manager.format_records(records):
            print(line)

    def _menu_query(self):
        if not self._require_employees():
            return
        emp_id = ask("Enter employee ID: ")
        record = self.manager.find_by_id(emp_id)
        if record is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        for line in self.manager.format_records([record]):
            print(line)

    # ------------------------------------------------------------------ lottery menus
    def _menu_configure_and_draw(self):
        if not self._require_employees():
            return
        while True:
            print("\n---------- Lottery Rule Configuration ----------")
            print("1. Add prize")
            print("2. View rule summary")
            print("3. Change prize order")
            print("4. Remove prize")
            print("5. Confirm rules and start draw")
            print("0. Back to main menu")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                print(self.rule_config.build_summary())
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                self._remove_prize()
            elif choice == "5":
                if self.rule_config.prize_count() == 0:
                    print("No prizes configured yet.")
                    continue
                print(self.rule_config.build_summary())
                if ask_yes_no("Confirm and start the draw? (y/n): "):
                    self._execute_draw()
                    return
                print("Draw cancelled. You may adjust the rules.")
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if self.rule_config.prize_count() >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = ask("Prize name: ")
        quantity = ask_int("Number of items (positive integer): ", 1, 10 ** 9)
        print("Weight rule:")
        rule_keys = list(WEIGHT_RULE_LABELS.keys())
        for index, key in enumerate(rule_keys, start=1):
            print(f"  {index}. {WEIGHT_RULE_LABELS[key]} ({key})")
        rule_index = ask_int("Select weight rule: ", 1, len(rule_keys))
        weight_rule = rule_keys[rule_index - 1]
        allow_duplicate = ask_yes_no("Allow winners to win again in later prizes? (y/n): ")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print("Prize added.")

    def _move_prize(self):
        count = self.rule_config.prize_count()
        if count < 2:
            print("At least two prizes are needed to change the order.")
            return
        source = ask_int("Position of prize to move: ", 1, count)
        target = ask_int("New position: ", 1, count)
        self.rule_config.move_prize(source - 1, target - 1)
        print("Prize order updated.")

    def _remove_prize(self):
        count = self.rule_config.prize_count()
        if count == 0:
            print("No prizes to remove.")
            return
        position = ask_int("Position of prize to remove: ", 1, count)
        self.rule_config.remove_prize(position - 1)
        print("Prize removed.")

    def _execute_draw(self):
        prizes = self.rule_config.get_prizes()
        try:
            results = self.engine.execute_lottery(self.manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        print("Draw completed. Use menu option 6 to view results.")

    # ------------------------------------------------------------------ result menus
    def _menu_view_results(self):
        self.display.display_results()

    def _menu_fairness(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.manager.employees)

    def _menu_save(self):
        if not self._require_employees():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
