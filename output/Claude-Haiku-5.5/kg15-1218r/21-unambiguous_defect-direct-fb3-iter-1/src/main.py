"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""
import os
import sys

# Make sure the src directory is importable when the script is run from anywhere.
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


def _ask(prompt):
    return input(prompt).strip()


def _ask_int(prompt):
    while True:
        raw = _ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value <= 0:
            print("The value must be a positive integer.")
            continue
        return value


def _ask_yes_no(prompt):
    while True:
        raw = _ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def _print_employee_table(employees):
    print(f"{'No.':>4}  {'Name':<12} {'Employee ID':<12} {'Dept':<5} {'Points':>8} {'Tenure(m)':>10}")
    for index, e in enumerate(employees, 1):
        print(f"{index:>4}  {e['name']:<12} {e['employee_id']:<12} "
              f"{e['employee_id'][:2]:<5} {e['score']:>8} {e['tenure']:>10}")


class LotteryApp:
    """Interactive command-line controller tying all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    @property
    def employees(self):
        return self.employee_manager.employees

    # ------------------------------------------------------------------ menus
    def run(self):
        while True:
            print()
            print("=" * 60)
            print("Cheng Qingdao District 1 Lottery System")
            print("=" * 60)
            print("1. Import employee list")
            print("2. Employee statistics")
            print("3. Preview employees (top 10 by tenure)")
            print("4. Query employee by ID")
            print("5. Configure lottery rules and run draw")
            print("6. View draw results")
            print("7. View fairness report")
            print("8. Save results and fairness report (TXT)")
            print("0. Exit")
            try:
                choice = _ask("Select an option: ")
                if choice == "1":
                    self._import_employees()
                elif choice == "2":
                    self._show_statistics()
                elif choice == "3":
                    self._preview()
                elif choice == "4":
                    self._query()
                elif choice == "5":
                    self._rule_menu()
                elif choice == "6":
                    self._view_results()
                elif choice == "7":
                    self._view_fairness()
                elif choice == "8":
                    self._save()
                elif choice == "0":
                    print("Goodbye.")
                    return
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

    # ------------------------------------------------------- employee actions
    def _import_employees(self):
        path = _ask("Enter the path of the employee file (CSV/TXT): ").strip('"').strip("'")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(str(exc))
            return
        print(f"Import successful: {len(employees)} employee(s) loaded.")
        self._show_statistics()

    def _show_statistics(self):
        if not self.employees:
            print("No employee data. Please import an employee list first.")
            return
        print(self.employee_manager.format_statistics())

    def _preview(self):
        if not self.employees:
            print("No employee data. Please import an employee list first.")
            return
        ascending = _ask("Sort by tenure: 1) ascending  2) descending: ") != "2"
        order = "ascending" if ascending else "descending"
        rows = self.employee_manager.preview_by_tenure(ascending=ascending)
        print(f"Top {len(rows)} records sorted by tenure ({order}):")
        _print_employee_table(rows)

    def _query(self):
        if not self.employees:
            print("No employee data. Please import an employee list first.")
            return
        emp_id = _ask("Enter employee ID: ")
        employee = self.employee_manager.find_by_id(emp_id)
        if employee is None:
            print(f"No employee found with ID '{emp_id}'.")
            return
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department code: {employee['employee_id'][:2]}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment: {employee['tenure']} months")

    # ---------------------------------------------------------- rule actions
    def _rule_menu(self):
        while True:
            print()
            print("Lottery Rule Configuration")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show current rules")
            print("5. Confirm rules and start draw")
            print("0. Back to main menu")
            try:
                choice = _ask("Select an option: ")
                if choice == "1":
                    self._add_prize()
                elif choice == "2":
                    self._remove_prize()
                elif choice == "3":
                    self._reorder_prize()
                elif choice == "4":
                    self._show_rules()
                elif choice == "5":
                    if self._confirm_and_draw():
                        return
                elif choice == "0":
                    return
                else:
                    print("Invalid option, please try again.")
            except (EOFError, KeyboardInterrupt):
                print("\nReturning to main menu.")
                return

    def _choose_weight_rule(self):
        print("Select weight calculation rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        mapping = {"1": "equal", "2": "score", "3": "tenure"}
        while True:
            choice = _ask("Choice (1-3): ")
            if choice in mapping:
                return mapping[choice]
            print("Please enter 1, 2 or 3.")

    def _add_prize(self):
        if self.rule_config.is_full():
            print(f"At most {RuleConfig.MAX_PRIZES} prizes can be configured.")
            return
        name = _ask("Prize name (must be unique): ")
        quantity = _ask_int("Number of items (positive integer): ")
        weight_rule = self._choose_weight_rule()
        allow_duplicate = _ask_yes_no(
            "Allow winners of this prize to win again in later prizes? (y/n): ")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _remove_prize(self):
        if not self.rule_config.get_prizes():
            print("No prizes configured.")
            return
        self._show_rules()
        index = _ask_int("Enter the number of the prize to remove: ") - 1
        try:
            removed = self.rule_config.remove_prize(index)
            print(f"Removed prize '{removed['name']}'.")
        except IndexError:
            print("Invalid prize number.")

    def _reorder_prize(self):
        if len(self.rule_config.get_prizes()) < 2:
            print("At least two prizes are needed to change the order.")
            return
        self._show_rules()
        index = _ask_int("Enter the number of the prize to move: ") - 1
        direction = _ask("Move up (u) or down (d): ").lower()
        if direction not in ("u", "d"):
            print("Please enter 'u' or 'd'.")
            return
        step = -1 if direction == "u" else 1
        try:
            self.rule_config.move_prize(index, step)
            print("Prize order updated.")
        except IndexError:
            print("Invalid prize number or the prize cannot be moved further.")

    def _show_rules(self):
        if not self.rule_config.get_prizes():
            print("No prizes configured.")
            return
        print(self.rule_config.summary())

    def _confirm_and_draw(self):
        if not self.employees:
            print("No employee data. Please import an employee list first.")
            return False
        if not self.rule_config.get_prizes():
            print("No prizes configured. Please add at least one prize.")
            return False
        print()
        print(self.rule_config.summary())
        if self.rule_config.has_repeat_risk():
            print("WARNING: Repeat-winner risk detected. Winners of a prize that allows "
                  "repeat wins may win again in later prizes.")
        if not _ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled. You can adjust the rules and try again.")
            return False

        prizes = self.rule_config.get_prizes()
        self.display.set_prize_rules(prizes)
        try:
            results = self.engine.execute_lottery(self.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return False

        self.results = results
        self.display.set_results(results)
        print("Draw completed.")
        self.display.display_results()
        return True

    # ---------------------------------------------------------- result views
    def _view_results(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_results()

    def _view_fairness(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employees)

    def _save(self):
        if self.results is None:
            print("No draw results yet. Please run a draw first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    main()
