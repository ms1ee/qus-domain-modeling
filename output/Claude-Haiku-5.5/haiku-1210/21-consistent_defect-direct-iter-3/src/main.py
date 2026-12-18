"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    MAX_PRIZES,
    WEIGHT_RULE_OPTIONS,
    RuleConfig,
)
from utils.file_utils import FileUtils  # noqa: E402

MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. Show fairness report
9. Save results to TXT
0. Exit
"""


class LotteryApp:
    """Interactive console application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.results = None

    # ------------------------------------------------------------ helpers

    def _ask(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise SystemExit(0)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _ask_positive_int(self, prompt):
        while True:
            answer = self._ask(prompt)
            if answer.isdigit() and int(answer) > 0:
                return int(answer)
            print("Please enter a positive integer.")

    def _ask_index(self, prompt, count):
        """Ask for a 1-based index in [1, count] and return it 0-based."""
        while True:
            answer = self._ask(prompt)
            if answer.isdigit() and 1 <= int(answer) <= count:
                return int(answer) - 1
            print(f"Please enter a number between 1 and {count}.")

    # ------------------------------------------------------------ main loop

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.show_fairness_report,
            "9": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = self._ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------ employees

    def import_employees(self):
        path = self._ask("Enter the path of the employee CSV/text file: ")
        try:
            self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        count = len(self.employee_manager.employees)
        print(f"Import successful: {count} record(s) loaded.")
        self.show_statistics()

    def show_statistics(self):
        if not self.employee_manager.has_data():
            print("No employee data loaded. Please import first (option 1).")
            return
        print(self.employee_manager.format_statistics())

    def preview_employees(self):
        if not self.employee_manager.has_data():
            print("No employee data loaded. Please import first (option 1).")
            return
        descending = self._ask_yes_no(
            "Sort by length of employment descending? (y = descending, n = ascending): "
        )
        records = self.employee_manager.preview(descending=descending)
        print(f"Top {len(records)} record(s) sorted by length of employment "
              f"({'descending' if descending else 'ascending'}):")
        self._print_employee_table(records)

    def query_employee(self):
        if not self.employee_manager.has_data():
            print("No employee data loaded. Please import first (option 1).")
            return
        employee_id = self._ask("Enter employee ID: ")
        record = self.employee_manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID {employee_id}.")
            return
        self._print_employee_table([record])

    @staticmethod
    def _print_employee_table(records):
        print(
            f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
            f"{'Points':<8}{'Tenure(m)':<10}"
        )
        for index, emp in enumerate(records, start=1):
            print(
                f"{index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}"
            )

    # ------------------------------------------------------------ rules

    def _print_prizes(self):
        prizes = self.rules.prizes
        if not prizes:
            print("No prizes configured yet.")
            return
        print("Current prizes:")
        for index, prize in enumerate(prizes, start=1):
            repeat = "allowed" if prize["allow_duplicate"] else "not allowed"
            print(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {prize['weight_rule']} | repeated wins: {repeat}"
            )

    def configure_rules(self):
        while True:
            self._print_prizes()
            print("1. Add prize  2. Remove prize  3. Change prize order  4. Finish configuration")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._remove_prize_interactive()
            elif choice == "3":
                self._move_prize_interactive()
            elif choice == "4":
                if len(self.rules) == 0:
                    print("Please add at least one prize.")
                    continue
                print(self.rules.summary_text())
                if self._ask_yes_no("Save these rules? (y/n): "):
                    print("Rules saved. Use option 6 to run the lottery.")
                    return
            else:
                print("Invalid option, please try again.")

    def _add_prize_interactive(self):
        if self.rules.is_full():
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Number of items: ")
        print("Weight rules:")
        for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
            print(f"  {key}. {label}")
        print("  Uniform: every employee has an equal chance.")
        print("  Points-based: probability inversely proportional to participation points.")
        print("  Tenure-based: probability proportional to length of employment.")
        choice = self._ask_index("Select weight rule (1-3): ", len(WEIGHT_RULE_OPTIONS))
        weight_rule = WEIGHT_RULE_OPTIONS[str(choice + 1)][0]
        allow_duplicate = self._ask_yes_no(
            "Allow employees who already won to win this prize again? (y/n): "
        )
        try:
            prize = self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {prize['name']}")

    def _remove_prize_interactive(self):
        if len(self.rules) == 0:
            print("No prizes to remove.")
            return
        index = self._ask_index("Enter prize number to remove: ", len(self.rules))
        removed = self.rules.remove_prize(index)
        print(f"Removed prize: {removed['name']}")

    def _move_prize_interactive(self):
        if len(self.rules) < 2:
            print("At least two prizes are required to change order.")
            return
        source = self._ask_index("Enter prize number to move: ", len(self.rules))
        target = self._ask_index("Enter new position: ", len(self.rules))
        self.rules.move_prize(source, target)
        print("Prize order updated.")

    # ------------------------------------------------------------ draw

    def run_draw(self):
        if not self.employee_manager.has_data():
            print("No employee data loaded. Please import first (option 1).")
            return
        if len(self.rules) == 0:
            print("No prizes configured. Please configure rules first (option 5).")
            return
        print(self.rules.summary_text())
        if not self._ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        employees = self.employee_manager.employees
        self.results = self.engine.execute_lottery(employees, self.rules.prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 6).")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 6).")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first (option 6).")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
