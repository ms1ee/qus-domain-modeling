"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError, get_department
from modules.rule_config import (
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
    WEIGHT_RULE_CHOICES,
    build_prize,
    move_prize,
    repeated_winner_risk,
    rule_summary_lines,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.console import enable_ansi


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Employee statistics summary
3. Preview / query employees
4. Configure lottery rules and run draw
5. Adjust prize order
6. Run draw with current rules
7. View draw results
8. View fairness report
9. Save results and fairness report to TXT
0. Exit
"""


def ask(prompt):
    """Read a stripped line of user input."""
    return input(prompt).strip()


def ask_yes_no(prompt):
    """Ask a yes/no question until a valid answer is given."""
    while True:
        answer = ask(prompt + " (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def ask_positive_int(prompt):
    """Ask for a positive integer until a valid value is entered."""
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a positive integer.")
            continue
        if value <= 0:
            print("Please enter a positive integer.")
            continue
        return value


def ask_weight_rule():
    """Ask the user to choose a weight calculation rule."""
    print("Weight calculation rule:")
    for key, rule in WEIGHT_RULE_CHOICES.items():
        print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
    while True:
        choice = ask("Choose 1/2/3: ")
        if choice in WEIGHT_RULE_CHOICES:
            return WEIGHT_RULE_CHOICES[choice]
        print("Invalid choice, please enter 1, 2 or 3.")


def format_employee_row(index, employee):
    """Format a single employee record as a table row."""
    return (
        f"{index:<5}{employee['name']:<16}{str(employee['employee_id']):<14}"
        f"{get_department(employee['employee_id']):<6}"
        f"{employee['score']:>8}{employee['tenure']:>11}"
    )


def format_employee_header():
    return f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.prizes = []
        self.results = None

    # ------------------------------------------------------------------ helpers
    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    # ------------------------------------------------------------ menu actions
    def import_employees(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"').strip("'")
        try:
            employees = self.employee_manager.load_from_file(path)
        except EmployeeImportError as error:
            print(error)
            return
        self.employees = employees
        print(f"Import successful: {len(employees)} employee(s) loaded.")

    def show_summary(self):
        if not self._require_employees():
            return
        summary = self.employee_manager.compute_summary(self.employees)
        print("\n=== Employee Statistics Summary ===")
        print(f"Total employees: {summary['total']}")
        print("Department headcount ratios (dept = first 2 digits of employee ID):")
        for dept, info in summary["departments"].items():
            print(f"  {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['score_max']}")
        print(f"  Minimum: {summary['score_min']}")
        print(f"  Average: {summary['score_avg']:.2f}")

    def preview_or_query(self):
        if not self._require_employees():
            return
        print("a. Preview top 10 by tenure (ascending)")
        print("d. Preview top 10 by tenure (descending)")
        print("q. Query employee by ID")
        choice = ask("Choose a/d/q: ").lower()
        if choice in ("a", "d"):
            descending = choice == "d"
            rows = self.employee_manager.preview(self.employees, descending=descending)
            order = "descending" if descending else "ascending"
            print(f"\nTop {len(rows)} records by tenure ({order}):")
            print(format_employee_header())
            for index, employee in enumerate(rows, start=1):
                print(format_employee_row(index, employee))
        elif choice == "q":
            employee_id = ask("Enter employee ID: ")
            employee = self.employee_manager.find_by_id(self.employees, employee_id)
            if employee is None:
                print(f"Employee ID {employee_id} not found.")
            else:
                print(format_employee_header())
                print(format_employee_row(1, employee))
        else:
            print("Invalid choice.")

    def configure_rules(self):
        if not self._require_employees():
            return
        self.prizes = []
        print(f"Configure up to {MAX_PRIZES} prizes.")
        while len(self.prizes) < MAX_PRIZES:
            print(f"\n-- Prize #{len(self.prizes) + 1} --")
            name = ask("Prize name: ")
            quantity = ask_positive_int("Number of items: ")
            rule = ask_weight_rule()
            allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
            try:
                prize = build_prize(name, quantity, rule, allow_duplicate, self.prizes)
            except ValueError as error:
                print(f"Invalid prize configuration: {error}. Please re-enter this prize.")
                continue
            self.prizes.append(prize)
            if len(self.prizes) >= MAX_PRIZES:
                print(f"Maximum of {MAX_PRIZES} prizes reached.")
                break
            if not ask_yes_no("Add another prize?"):
                break

        if not self.prizes:
            print("No prizes configured.")
            return

        print("\n=== Rule Summary ===")
        for line in rule_summary_lines(self.prizes):
            print(line)
        if repeated_winner_risk(self.prizes):
            print("WARNING: Repeated winners are possible under the current configuration.")

        if ask_yes_no("Confirm the rules and start the draw?"):
            self._execute_draw()
        else:
            print("Draw cancelled. The rules have been kept.")

    def adjust_prize_order(self):
        if not self.prizes:
            print("No prizes configured yet.")
            return
        print("\nCurrent prize order:")
        for index, prize in enumerate(self.prizes, start=1):
            print(f"  {index}. {prize['name']} (quantity: {prize['quantity']})")
        try:
            source = int(ask("Position to move from: "))
            target = int(ask("New position: "))
            self.prizes = move_prize(self.prizes, source - 1, target - 1)
        except (ValueError, IndexError) as error:
            print(f"Could not adjust order: {error}")
            return
        print("Prize order updated.")

    def run_draw(self):
        if not self._require_employees():
            return
        if not self.prizes:
            print("No prizes configured. Please configure lottery rules first (option 4).")
            return
        if ask_yes_no("Start the draw with the current rules?"):
            self._execute_draw()
        else:
            print("Draw cancelled.")

    def _execute_draw(self):
        print("\nStarting draw...")
        results = self.engine.execute_lottery(self.employees, self.prizes)
        self.results = results
        self.display.set_results(results)
        print("Draw completed.\n")
        self.display.display_results()

    def view_results(self):
        if not self.results:
            print("No draw results available. Please run the draw first.")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.results:
            print("No draw results available. Please run the draw first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self.results:
            print("No draw results available. Please run the draw first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")

    # ---------------------------------------------------------------- main loop
    def run(self):
        enable_ansi()
        while True:
            print(MENU)
            choice = ask("Choose an option: ")
            try:
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_summary()
                elif choice == "3":
                    self.preview_or_query()
                elif choice == "4":
                    self.configure_rules()
                elif choice == "5":
                    self.adjust_prize_order()
                elif choice == "6":
                    self.run_draw()
                elif choice == "7":
                    self.view_results()
                elif choice == "8":
                    self.view_fairness()
                elif choice == "9":
                    self.save_results()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break


def main():
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
