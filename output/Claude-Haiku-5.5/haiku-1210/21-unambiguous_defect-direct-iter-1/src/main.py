"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator, WEIGHT_RULES, WEIGHT_RULE_ORDER, MAX_PRIZES  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


def ask(prompt):
    """Read a stripped line from the user."""
    return input(prompt).strip()


def ask_int(prompt, minimum=1):
    """Read an integer that is at least `minimum`."""
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value < minimum:
            print(f"Value must be at least {minimum}.")
            continue
        return value


def ask_yes_no(prompt):
    """Read a yes/no answer and return a boolean."""
    while True:
        raw = ask(prompt + " [y/n]: ").lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer 'y' or 'n'.")


class LotteryApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results = None

    @property
    def employees(self):
        return self.manager.employees

    # ------------------------------------------------------------------ menus
    def run(self):
        print("=" * 60)
        print("Cheng Qingdao District 1 Lottery System")
        print("=" * 60)
        while True:
            print()
            print("MAIN MENU")
            print("  1. Import employee list")
            print("  2. Employee list summary")
            print("  3. Preview employees (top 10 by length of employment)")
            print("  4. Query employee by ID")
            print("  5. Configure lottery rules and run draw")
            print("  6. View draw results")
            print("  7. Show fairness report")
            print("  8. Save results and fairness report to TXT")
            print("  0. Exit")
            try:
                choice = ask("Select an option: ")
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_summary()
                elif choice == "3":
                    self.preview()
                elif choice == "4":
                    self.query_employee()
                elif choice == "5":
                    self.configure_and_draw()
                elif choice == "6":
                    self.view_results()
                elif choice == "7":
                    self.show_fairness()
                elif choice == "8":
                    self.save_outputs()
                elif choice == "0":
                    print("Goodbye.")
                    break
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

    # --------------------------------------------------------- employee list
    def import_employees(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        try:
            records = self.manager.load_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. Previous data (if any) is kept.")
            return
        print(f"Imported {len(records)} employee records successfully.")
        self.manager.print_summary()

    def show_summary(self):
        self.manager.print_summary()

    def preview(self):
        if not self.employees:
            print("No employee data loaded.")
            return
        print("1. Ascending by length of employment")
        print("2. Descending by length of employment")
        order = ask_int("Select order: ", minimum=1)
        if order not in (1, 2):
            print("Invalid choice.")
            return
        self.manager.print_preview(descending=(order == 2))

    def query_employee(self):
        if not self.employees:
            print("No employee data loaded.")
            return
        emp_id = ask("Enter employee ID: ")
        record = self.manager.query_by_id(emp_id)
        if record is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        print(f"Name: {record['name']}")
        print(f"Employee ID: {record['employee_id']}")
        print(f"Department: {record['department']}")
        print(f"Participation points: {record['score']}")
        print(f"Length of employment: {record['tenure']} months")

    # --------------------------------------------------------- rule config
    def configure_and_draw(self):
        if not self.employees:
            print("Please import an employee list first.")
            return
        while True:
            print()
            print("RULE CONFIGURATION")
            print("  1. Add prize")
            print("  2. Change prize order")
            print("  3. Remove prize")
            print("  4. Show current rules")
            print("  5. Finish configuration and start draw")
            print("  0. Back to main menu")
            choice = ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._reorder_prizes()
            elif choice == "3":
                self._remove_prize()
            elif choice == "4":
                self._show_rules()
            elif choice == "5":
                if self._finalize_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _show_rules(self):
        if not self.configurator.get_prizes():
            print("No prizes configured.")
            return
        print(self.configurator.build_summary(len(self.employees)))

    def _add_prize(self):
        if len(self.configurator.get_prizes()) >= MAX_PRIZES:
            print(f"Maximum of {MAX_PRIZES} prizes reached.")
            return
        name = ask("Prize name (must be unique): ")
        quantity = ask_int("Number of items: ", minimum=1)
        print("Weight calculation rule:")
        for idx, key in enumerate(WEIGHT_RULE_ORDER, start=1):
            print(f"  {idx}. {WEIGHT_RULES[key]}")
        choice = ask_int("Select rule (1-3): ", minimum=1)
        if choice > len(WEIGHT_RULE_ORDER):
            print("Invalid weight rule.")
            return
        allow_dup = ask_yes_no("Allow repeated wins for this prize?")
        try:
            self.configurator.add_prize(name, quantity, WEIGHT_RULE_ORDER[choice - 1], allow_dup)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _reorder_prizes(self):
        prizes = self.configurator.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are needed to change the order.")
            return
        self._show_rules()
        from_idx = ask_int("Prize number to move: ", minimum=1)
        to_idx = ask_int("New position: ", minimum=1)
        try:
            self.configurator.move_prize(from_idx - 1, to_idx - 1)
            print("Prize order updated.")
        except (IndexError, ValueError) as exc:
            print(f"Error: {exc}")

    def _remove_prize(self):
        if not self.configurator.get_prizes():
            print("No prizes to remove.")
            return
        self._show_rules()
        idx = ask_int("Prize number to remove: ", minimum=1)
        try:
            removed = self.configurator.remove_prize(idx - 1)
            print(f"Removed prize '{removed['name']}'.")
        except IndexError as exc:
            print(f"Error: {exc}")

    def _finalize_and_draw(self):
        """Show rule summary, confirm, and run the draw. Returns True when the draw ran."""
        if not self.configurator.get_prizes():
            print("Please add at least one prize before drawing.")
            return False
        print()
        print(self.configurator.build_summary(len(self.employees)))
        if self.configurator.has_repeat_risk():
            print("WARNING: Repeated winners are possible under the current configuration.")
        if not ask_yes_no("Confirm the rules and start the draw?"):
            print("Draw cancelled. You may continue editing the rules.")
            return False
        self.results = self.engine.execute_lottery(self.employees, self.configurator.get_prizes())
        self.display.set_results(self.results)
        print()
        print("Draw completed.")
        self.display.display_results()
        return True

    # --------------------------------------------------------- results
    def view_results(self):
        if not self.results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.results:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_outputs(self):
        if not self.results:
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences on Windows terminals
    LotteryApp().run()


if __name__ == "__main__":
    main()
