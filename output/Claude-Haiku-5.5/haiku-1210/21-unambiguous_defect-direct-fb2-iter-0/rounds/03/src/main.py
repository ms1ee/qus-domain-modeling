"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, format_table
from modules.rule_config import RuleConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import EmployeeImportError


class App:
    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee statistics
3. Preview top 10 by length of employment
4. Query employee by ID
5. Configure lottery prizes
6. Adjust prize order
7. Run lottery
8. View draw results
9. View fairness report
10. Save results and report to TXT
0. Exit
"""


def ask(prompt):
    return input(prompt).strip()


def ask_yes_no(prompt):
    return ask(prompt + " (y/n): ").lower() in ("y", "yes")


def import_list(app):
    path = ask("Enter employee list file path: ").strip('"')
    try:
        count = app.manager.import_file(path)
    except EmployeeImportError as error:
        print(f"导入终止：{error}")
        return
    print(f"Imported {count} record(s) from {path}.")
    print(app.manager.format_summary())


def show_statistics(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    print(app.manager.format_summary())


def preview(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    order = ask("Sort by tenure - (a)scending or (d)escending? [d]: ").lower() or "d"
    descending = not order.startswith("a")
    print(format_table(app.manager.preview(descending=descending)))


def query(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    employee_id = ask("Enter employee ID: ")
    record = app.manager.find_by_id(employee_id)
    if record is None:
        print("Employee not found.")
    else:
        print(format_table([record]))


def configure_prizes(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    while len(app.rules.get_prizes()) < RuleConfig.MAX_PRIZES:
        name = ask("Prize name (empty to finish): ")
        if not name:
            break
        quantity_text = ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            continue
        print("Weighting rule: 1) Uniform  2) Points-based  3) Tenure-based")
        choice = ask("Select rule [1-3]: ")
        rule = {"1": "equal", "2": "score", "3": "tenure"}.get(choice)
        if rule is None:
            print("Invalid weighting rule.")
            continue
        allow = ask_yes_no("Allow repeated wins for this prize?")
        try:
            app.rules.add_prize(name, quantity, rule, allow)
            print(f"Prize '{name}' added.")
        except ValueError as error:
            print(f"Invalid configuration: {error}")

    print(app.rules.summary_text(len(app.manager.employees)))
    print("Prize configuration complete.")


def adjust_order(app):
    prizes = app.rules.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return
    while True:
        for index, prize in enumerate(app.rules.get_prizes(), start=1):
            print(f"{index}. {prize['name']} (quantity {prize['quantity']})")
        command = ask("Enter 'u N' to move up, 'd N' to move down, or 'b' to go back: ").lower()
        if command in ("b", ""):
            return
        parts = command.split()
        if len(parts) != 2 or parts[0] not in ("u", "d") or not parts[1].isdigit():
            print("Invalid command.")
            continue
        position = int(parts[1]) - 1
        if not app.rules.move_prize(position, up=(parts[0] == "u")):
            print("Cannot move that prize in that direction.")


def run_lottery(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    prizes = app.rules.get_prizes()
    if not prizes:
        print("Please configure at least one prize first.")
        return
    print(app.rules.summary_text(len(app.manager.employees)))
    if app.rules.has_repeat_risk():
        print("Reminder: repeated winners are possible under the current settings.")
    if not ask_yes_no("Confirm and start the draw?"):
        print("Draw cancelled.")
        return
    try:
        results = app.engine.execute_lottery(app.manager.employees, prizes)
    except ValueError as error:
        print(f"Draw failed: {error}")
        return
    app.display.set_results(results)
    print("Draw completed.")
    app.display.display_results()


def view_results(app):
    app.display.display_results()


def view_fairness(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    app.display.display_fairness_report(app.manager.employees)


def save_results(app):
    if not app.manager.is_loaded():
        print("Please import an employee list first.")
        return
    path = app.display.save_report(app.manager.employees)
    print(f"Results and fairness report saved to: {path}")


ACTIONS = {
    "1": import_list,
    "2": show_statistics,
    "3": preview,
    "4": query,
    "5": configure_prizes,
    "6": adjust_order,
    "7": run_lottery,
    "8": view_results,
    "9": view_fairness,
    "10": save_results,
}


def main():
    app = App()
    while True:
        print(MENU)
        try:
            choice = ask("Select an option: ")
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if choice == "0":
            print("Goodbye.")
            break
        action = ACTIONS.get(choice)
        if action is None:
            print("Invalid option, please try again.")
            continue
        try:
            action(app)
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
