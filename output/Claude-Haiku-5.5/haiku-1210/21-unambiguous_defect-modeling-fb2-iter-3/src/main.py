"""Entry point and command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import (  # noqa: E402
    EmployeeList,
    ListImportError,
    PREVIEW_SIZE,
    format_employee_table,
)
from modules.lottery_config import LotteryConfiguration, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine, MAX_PRIZES  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

WEIGHT_RULE_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive console application that wires all modules together."""

    MENU = """
========== Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview employees (top 10 by tenure)
4. Query employee by ID
5. Configure prizes
6. Adjust prize order
7. Run lottery
8. View draw results
9. View fairness report
10. Save results and fairness report (TXT)
0. Exit
====================================="""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.config = LotteryConfiguration()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._ask(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please answer 'y' or 'n'.")

    def _ask_int(self, prompt, minimum=1, maximum=None):
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter an integer.")
                continue
            if value < minimum or (maximum is not None and value > maximum):
                if maximum is None:
                    print(f"Please enter an integer >= {minimum}.")
                else:
                    print(f"Please enter an integer between {minimum} and {maximum}.")
                continue
            return value

    def _ask_weight_rule(self):
        print("Weight calculation rule:")
        print("  1. Uniform weighting (equal chance for everyone)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        while True:
            choice = self._ask("Select rule (1/2/3): ")
            if choice in WEIGHT_RULE_CHOICES:
                return WEIGHT_RULE_CHOICES[choice]
            print("Please enter 1, 2 or 3.")

    # ------------------------------------------------------------------
    # Menu actions
    # ------------------------------------------------------------------
    def import_list(self):
        path = self._ask("Enter the path of the employee list file (CSV/TXT): ")
        try:
            count = self.employee_list.import_file(path)
        except ListImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated.")
            return
        self.display.set_results({})
        self.config.confirmed = False
        print(f"Successfully imported {count} employee record(s).")
        print(self.employee_list.build_summary())

    def show_statistics(self):
        if not self.employee_list.is_loaded():
            print("No employee list imported yet.")
            return
        print(self.employee_list.build_summary())

    def preview_employees(self):
        if not self.employee_list.is_loaded():
            print("No employee list imported yet.")
            return
        print("Sort order:")
        print("  1. Ascending (shortest tenure first)")
        print("  2. Descending (longest tenure first)")
        choice = self._ask_int("Select order (1/2): ", 1, 2)
        rows = self.employee_list.preview(ascending=(choice == 1))
        print(f"Top {min(PREVIEW_SIZE, self.employee_list.total_count)} records by length of employment:")
        print(format_employee_table(rows))

    def query_employee(self):
        if not self.employee_list.is_loaded():
            print("No employee list imported yet.")
            return
        employee_id = self._ask("Enter employee ID: ")
        employee = self.employee_list.query(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['department']}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def configure_prizes(self):
        if self.config.total_prizes > 0:
            if self._ask_yes_no("Clear existing prizes before configuring? (y/n): "):
                self.config.reset()
        while True:
            if self.config.total_prizes >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            print(f"Prizes configured: {self.config.total_prizes}/{MAX_PRIZES}")
            name = self._ask("Prize name (must be unique): ")
            quantity = self._ask_int("Number of items (positive integer): ", 1)
            rule = self._ask_weight_rule()
            allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
            try:
                prize = self.config.add_prize(name, quantity, rule, allow_duplicate)
            except ValueError as exc:
                print(f"Error: {exc}")
            else:
                print(f"Added prize '{prize['name']}'.")
            if self.config.total_prizes >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break
        if self.config.total_prizes:
            print(self.config.summary_text())

    def adjust_prize_order(self):
        count = self.config.total_prizes
        if count < 2:
            print("At least two prizes are required to change the order.")
            return
        print(self.config.summary_text())
        source = self._ask_int(f"Position of the prize to move (1-{count}): ", 1, count)
        target = self._ask_int(f"New position (1-{count}): ", 1, count)
        self.config.move_prize(source, target)
        print("Prize order updated.")
        print(self.config.summary_text())

    def run_lottery(self):
        if not self.employee_list.is_loaded():
            print("Import an employee list before running the lottery.")
            return
        if self.config.total_prizes == 0:
            print("Configure at least one prize before running the lottery.")
            return
        print(self.config.summary_text())
        if not self._ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        self.config.confirm()
        try:
            results = self.engine.execute_lottery(self.employee_list.employees, self.config.prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        self.display.display_results()

    def view_fairness(self):
        if not self.employee_list.is_loaded():
            print("No employee list imported yet.")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if not self.display.has_results():
            print("No draw results available. Run the lottery first.")
            return
        if not self.employee_list.is_loaded():
            print("No employee list imported yet.")
            return
        try:
            path = self.display.save_report(self.employee_list.employees)
        except OSError as exc:
            print(f"Failed to save file: {exc}")
            return
        print(f"Results and fairness report saved to: {path}")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        actions = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_prizes,
            "6": self.adjust_prize_order,
            "7": self.run_lottery,
            "8": self.view_results,
            "9": self.view_fairness,
            "10": self.save_results,
        }
        while True:
            print(self.MENU)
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
            except Exception as exc:  # keep the interactive session alive
                print(f"Unexpected error: {exc}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
