"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import (  # noqa: E402
    EmployeeImportError,
    EmployeeManager,
    format_record_table,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import (  # noqa: E402
    WEIGHT_RULE_LABELS,
    PrizeConfigError,
    RuleConfigurator,
)


MAIN_MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. View summary statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery prizes
6. Run lottery
7. View draw results
8. View fairness report
9. Save draw results and fairness report to TXT
0. Exit
"""

RULE_MENU = """
-- Lottery Rule Configuration --
1. Add prize
2. Remove prize
3. Change prize order
4. Review rule summary and confirm
0. Back to main menu
"""


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    while True:
        answer = ask(prompt + " (y/n): ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def ask_int(prompt):
    while True:
        text = ask(prompt)
        try:
            return int(text)
        except ValueError:
            print("Please enter a valid integer.")


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    # ----- Employee list -----
    def import_employees(self):
        path = ask("Enter the path of the employee list file (CSV/TXT): ").strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"错误：{exc}")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        print(self.employee_manager.format_summary())

    def show_summary(self):
        if not self.employee_manager.has_employees():
            print("No employee list has been imported.")
            return
        print(self.employee_manager.format_summary())

    def preview(self):
        if not self.employee_manager.has_employees():
            print("No employee list has been imported.")
            return
        order = ask("Sort by length of employment: 1) ascending  2) descending: ")
        descending = order == "2"
        records = self.employee_manager.preview(descending=descending)
        print("Top records sorted by length of employment ("
              + ("descending" if descending else "ascending") + "):")
        print(format_record_table(records))

    def query(self):
        if not self.employee_manager.has_employees():
            print("No employee list has been imported.")
            return
        employee_id = ask("Enter employee ID: ")
        record = self.employee_manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(format_record_table([record]))

    # ----- Rule configuration -----
    def configure_rules(self):
        while True:
            print()
            print(self.rules.build_summary(self._employee_count()) if self.rules.prizes
                  else "No prizes configured.")
            print(RULE_MENU)
            choice = ask("Select: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._change_order()
            elif choice == "4":
                self._review_and_confirm()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _employee_count(self):
        if self.employee_manager.has_employees():
            return len(self.employee_manager.employees)
        return None

    def _add_prize(self):
        if len(self.rules.prizes) >= RuleConfigurator.MAX_PRIZES:
            print(f"A maximum of {RuleConfigurator.MAX_PRIZES} prizes is allowed.")
            return
        name = ask("Prize name: ")
        quantity = ask_int("Number of items (positive integer): ")
        print("Weight calculation rule:")
        print("  1) Uniform weighting (every employee has an equal chance)")
        print("  2) Points-based weighting (proportional to participation points)")
        print("  3) Tenure-based weighting (proportional to length of employment)")
        rule_choice = ask("Select 1-3: ")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        if rule_choice not in rule_map:
            print("Invalid weight rule selection.")
            return
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.rules.add_prize(name, quantity, rule_map[rule_choice], allow_duplicate)
            print(f"Prize '{name}' added.")
        except PrizeConfigError as exc:
            print(f"Error: {exc}")

    def _remove_prize(self):
        prizes = self.rules.prizes
        if not prizes:
            print("No prizes to remove.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")
        index = ask_int("Enter prize number to remove: ")
        try:
            self.rules.remove_prize(index - 1)
            print("Prize removed.")
        except PrizeConfigError as exc:
            print(f"Error: {exc}")

    def _change_order(self):
        prizes = self.rules.prizes
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']}")
        source = ask_int("Enter the prize number to move: ")
        target = ask_int("Enter the new position: ")
        try:
            self.rules.move_prize(source - 1, target - 1)
            print("Draw order updated.")
        except PrizeConfigError as exc:
            print(f"Error: {exc}")

    def _review_and_confirm(self):
        if not self.rules.prizes:
            print("No prizes configured.")
            return
        print(self.rules.build_summary(self._employee_count()))
        if self.rules.has_repeat_risk():
            print("Repeated-winner risk detected. Please review carefully.")
        if ask_yes_no("Confirm these rules and proceed to the draw process?"):
            self.rules.confirm()
            print("Rules confirmed. You can now run the lottery (menu option 6).")
        else:
            print("Rules not confirmed.")

    # ----- Draw -----
    def run_lottery(self):
        if not self.employee_manager.has_employees():
            print("No employee list has been imported.")
            return
        if not self.rules.prizes:
            print("No prizes configured. Please configure lottery prizes first.")
            return
        if not self.rules.confirmed:
            print("Lottery rules have not been confirmed. Please review and confirm them first.")
            return

        print(self.rules.build_summary(self._employee_count()))
        if not ask_yes_no("Start the draw now?"):
            print("Draw cancelled.")
            return

        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rules.prizes,
        )
        self.display.set_results(results)
        print("Draw completed.")
        self.display.display_results(use_color=True)

    def view_results(self):
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_results(use_color=True)

    def view_fairness(self):
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_report(self):
        if not self.display.has_results():
            print("No draw results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences on Windows terminals

    app = LotteryApp()
    actions = {
        "1": app.import_employees,
        "2": app.show_summary,
        "3": app.preview,
        "4": app.query,
        "5": app.configure_rules,
        "6": app.run_lottery,
        "7": app.view_results,
        "8": app.view_fairness,
        "9": app.save_report,
    }

    while True:
        try:
            choice = ask(MAIN_MENU + "Select: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if choice == "0":
            print("Goodbye.")
            break
        action = actions.get(choice)
        if action is None:
            print("Invalid option. Please try again.")
            continue
        try:
            action()
        except (EOFError, KeyboardInterrupt):
            print()
            break


if __name__ == "__main__":
    main()
