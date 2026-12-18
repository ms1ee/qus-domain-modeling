"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeImportError, EmployeeList  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.lottery_rule import MAX_PRIZES, WEIGHT_RULE_LABELS, LotteryRule  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee list statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and draw
6. View draw results
7. Show fairness report
8. Save results and fairness report (TXT)
0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    while True:
        answer = ask(prompt + " (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y or n.")


def ask_positive_int(prompt):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
            if value > 0:
                return value
        except ValueError:
            pass
        print("Please enter a positive integer.")


class LotteryApp:
    def __init__(self):
        self.employees = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_outputs,
        }
        try:
            while True:
                print(MENU)
                choice = ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    break
                action = actions.get(choice)
                if action is None:
                    print("Invalid option, please try again.")
                    continue
                try:
                    action()
                except (EmployeeImportError, ValueError) as exc:
                    print(f"Error: {exc}")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting.")

    def _require_employees(self):
        if self.employees.is_empty():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def import_employees(self):
        path = ask("Enter the path of the employee list file (CSV/text): ")
        count = self.employees.import_file(path)
        print(f"Successfully imported {count} employees.")
        print(self.employees.format_statistics())

    def show_statistics(self):
        if self._require_employees():
            print(self.employees.format_statistics())

    def preview_employees(self):
        if not self._require_employees():
            return
        order = ask("Sort order by length of employment (asc/desc) [asc]: ").lower() or "asc"
        for index, employee in enumerate(self.employees.preview(order), start=1):
            print(f"{index:>2}. {employee['name']} | ID: {employee['employee_id']} | "
                  f"Points: {employee['score']} | Tenure: {employee['tenure']} months")

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("Enter employee ID: ")
        employee = self.employees.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID {employee_id}.")
            return
        print(f"Name: {employee['name']}\nID: {employee['employee_id']}\n"
              f"Participation points: {employee['score']}\n"
              f"Length of employment: {employee['tenure']} months")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        while True:
            print(self.rule.summary_text())
            print("1. Add prize\n2. Change prize order\n3. Confirm and start draw\n0. Back")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._change_order()
            elif choice == "3":
                if self._confirm_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _add_prize(self):
        if self.rule.total_prizes() >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = ask("Prize name: ")
        quantity = ask_positive_int("Number of items: ")
        print("Weighting rule:")
        for key, label in WEIGHT_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[label]}")
        weight_rule = None
        while weight_rule is None:
            weight_rule = WEIGHT_CHOICES.get(ask("Select weighting rule (1-3): "))
            if weight_rule is None:
                print("Please enter 1, 2 or 3.")
        allow_duplicate = ask_yes_no(
            "Allow repeated wins (winners remain in the pool for later prizes)?"
        )
        try:
            self.rule.add_prize(name, quantity, weight_rule, allow_duplicate)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _change_order(self):
        if self.rule.total_prizes() < 2:
            print("At least two prizes are required to change the order.")
            return
        from_pos = ask_positive_int("Move prize from position: ")
        to_pos = ask_positive_int("To position: ")
        try:
            self.rule.move_prize(from_pos, to_pos)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _confirm_and_draw(self):
        if self.rule.total_prizes() == 0:
            print("No prizes configured.")
            return False
        if self.rule.has_repeat_winner_risk():
            print("WARNING: There is a risk of repeated winners across prizes.")
            if not ask_yes_no("Continue anyway?"):
                return False
        if not ask_yes_no("Confirm the rules and start the draw?"):
            return False

        self.rule.confirm()
        print("Starting the draw...")
        results = self.engine.execute_lottery(self.employees.get_employees(),
                                              self.rule.to_engine_prizes())
        self.display.set_results(results)
        self.has_draw = True
        print("Draw completed.")
        self.display.display_results()
        return True

    def view_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_fairness_report(self.employees.get_employees())

    def save_outputs(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        path = self.display.save_report(self.employees.get_employees())
        print(f"Results and fairness report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
