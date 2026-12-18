"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfig
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee summary statistics
3. Preview records (top 10 by tenure)
4. Query employee by ID
5. Configure lottery rules and run draw
6. Run draw with current rules
7. View draw results
8. Show fairness report
9. Save results and fairness report (TXT)
0. Exit
"""


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


class LotteryApp:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.employee_manager.print_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.configure_and_draw,
            "6": self.draw_with_current_rules,
            "7": self.display.display_results,
            "8": self.show_fairness,
            "9": self.save_report,
        }
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    # ------------------------------------------------------------ actions
    def import_employees(self):
        path = ask("Enter the path of the employee file (CSV or text): ")
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        print(f"Import successful. {len(employees)} records loaded.")
        self.employee_manager.print_summary()

    def preview(self):
        order = ask("Sort by tenure: 1) ascending  2) descending [1]: ") or "1"
        self.employee_manager.print_preview(ascending=(order != "2"))

    def query(self):
        employee_id = ask("Enter employee ID: ")
        self.employee_manager.print_query_result(employee_id)

    def show_fairness(self):
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_report(self):
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Report saved to: {path}")

    def configure_and_draw(self):
        if not self._ensure_employees():
            return
        self._configure_rules()
        self._confirm_and_draw()

    def draw_with_current_rules(self):
        if not self._ensure_employees():
            return
        self._confirm_and_draw()

    # ------------------------------------------------------------ helpers
    def _ensure_employees(self):
        if not self.employee_manager.employees:
            print("Please import the employee list first (option 1).")
            return False
        return True

    def _configure_rules(self):
        while True:
            print("\n-- Rule configuration --")
            print("a) Add prize   r) Remove prize   m) Move prize order")
            print("s) Show summary   d) Done")
            choice = ask("Select: ").lower()
            if choice == "a":
                self._add_prize()
            elif choice == "r":
                self._remove_prize()
            elif choice == "m":
                self._move_prize()
            elif choice == "s":
                print(self.rule_config.summary_text())
            elif choice == "d":
                if not self.rule_config.prizes:
                    print("At least one prize is required.")
                    continue
                return
            else:
                print("Invalid choice.")

    def _add_prize(self):
        if len(self.rule_config.prizes) >= RuleConfig.MAX_PRIZES:
            print(f"A maximum of {RuleConfig.MAX_PRIZES} prizes is allowed.")
            return
        name = ask("Prize name: ")
        quantity_text = ask("Number of items (positive integer): ")
        print("Weight rule: 1) Uniform  2) Points-based  3) Tenure-based")
        rule_choice = ask("Select weight rule [1]: ") or "1"
        rules = {"1": "equal", "2": "score", "3": "tenure"}
        if rule_choice not in rules:
            print("Invalid weight rule.")
            return
        repeat_text = ask("Allow repeated wins? (y/n) [n]: ").lower() or "n"
        try:
            quantity = int(quantity_text)
            self.rule_config.add_prize(
                name, quantity, rules[rule_choice], repeat_text == "y"
            )
            print("Prize added.")
        except ValueError as exc:
            if "invalid literal" in str(exc):
                print("Number of items must be a positive integer.")
            else:
                print(f"Invalid prize: {exc}")

    def _remove_prize(self):
        self._show_prize_list()
        text = ask("Enter prize number to remove: ")
        try:
            removed = self.rule_config.remove_prize(int(text) - 1)
            print(f"Removed prize '{removed['name']}'.")
        except ValueError:
            print("Invalid prize number.")

    def _move_prize(self):
        self._show_prize_list()
        text = ask("Enter current number and new number (e.g. 3 1): ")
        parts = text.split()
        try:
            if len(parts) != 2:
                raise ValueError
            self.rule_config.move_prize(int(parts[0]) - 1, int(parts[1]) - 1)
            print("Prize order updated.")
        except ValueError:
            print("Invalid input.")

    def _show_prize_list(self):
        prizes = self.rule_config.prizes
        if not prizes:
            print("No prizes configured.")
        for index, prize in enumerate(prizes, start=1):
            print(f"{index}. {prize['name']} (x{prize['quantity']})")

    def _confirm_and_draw(self):
        prizes = self.rule_config.prizes
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        print(self.rule_config.summary_text())
        if self.rule_config.has_repeat_risk():
            print("Warning: repeated winners are possible under the current configuration.")
        if ask("Confirm and start the draw? (y/n): ").lower() != "y":
            print("Draw cancelled.")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.results = results
        self.display.set_results(results)
        print("Draw completed.")
        self.display.display_results()


def main():
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
