"""Entry point: interactive command-line interface for the lottery system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import WEIGHT_CHOICES, RuleConfiguration  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


MENU = """
==== Cheng Qingdao District 1 Lottery System ====
 1. Import employee list
 2. Show summary statistics
 3. Preview records (top 10 by tenure)
 4. Query employee by ID
 5. Configure lottery rules
 6. Adjust prize order
 7. Run lottery draw
 8. View draw results
 9. View fairness report
10. Save results and report to TXT
 0. Exit
"""


class LotteryApp:
    """Coordinates the modules through a text menu."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfiguration()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_draw = False

    # ----- main loop -----

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.adjust_prize_order,
            "7": self.run_draw,
            "8": self.view_results,
            "9": self.view_fairness_report,
            "10": self.save_results,
        }
        while True:
            print(MENU)
            choice = self._input("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except ValueError as exc:
                print(f"Error: {exc}")

    # ----- employee management -----

    def import_employees(self):
        path = self._input("Enter employee file path (CSV/TXT): ")
        try:
            employees = self.employee_manager.import_file(path)
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {len(employees)} employee record(s).")
        self.rule_config.reset()
        self.display.set_results({})
        self.has_draw = False
        self.employee_manager.print_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        self.employee_manager.print_summary()

    def preview_records(self):
        if not self._require_employees():
            return
        order = self._input("Sort by tenure - (d)escending or (a)scending? [d]: ").lower()
        descending = order != "a"
        records = self.employee_manager.preview(descending=descending)
        print(f"Top {len(records)} record(s) sorted by tenure ({'descending' if descending else 'ascending'}):")
        print(EmployeeManager.row_header())
        for index, emp in enumerate(records, start=1):
            print(EmployeeManager.format_row(index, emp))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._input("Enter employee ID: ")
        emp = self.employee_manager.query_by_id(employee_id)
        if emp is None:
            print("No employee found with that ID.")
            return
        print(EmployeeManager.row_header())
        print(EmployeeManager.format_row(1, emp))

    # ----- rule configuration -----

    def configure_rules(self):
        if not self._require_employees():
            return
        self.rule_config.reset()
        self.display.set_results({})
        self.has_draw = False

        while len(self.rule_config.prizes) < RuleConfiguration.MAX_PRIZES:
            print(f"\nConfigured prizes: {len(self.rule_config.prizes)}/{RuleConfiguration.MAX_PRIZES}")
            name = self._input("Prize name: ")
            quantity = self._ask_positive_int("Number of items: ")
            print("Weight calculation rule:")
            for key, (_, label) in WEIGHT_CHOICES.items():
                print(f"  {key}. {label}")
            weight_key = self._input("Select weight rule [1-3]: ")
            if weight_key not in WEIGHT_CHOICES:
                print("Invalid weight rule selection, prize not added.")
            else:
                allow = self._ask_yes_no("Allow repeated wins for this prize? (y/n): ")
                try:
                    prize = self.rule_config.add_prize(
                        name, quantity, WEIGHT_CHOICES[weight_key][0], allow
                    )
                    print(f"Added prize: {prize['name']}")
                except ValueError as exc:
                    print(f"Error: {exc}")

            if len(self.rule_config.prizes) >= RuleConfiguration.MAX_PRIZES:
                break
            if not self._ask_yes_no("Add another prize? (y/n): "):
                break

        if not self.rule_config.prizes:
            print("No prizes configured.")
            return

        print()
        print(self.rule_config.summary_text())
        total_qty = self.rule_config.total_quantity()
        if total_qty > len(self.employee_manager.employees):
            print("Warning: total prize quantity exceeds the number of employees.")
        if self.rule_config.has_repeat_winner_risk():
            print("Warning: repeated winners are possible under the current configuration.")

        if self._ask_yes_no("Confirm rules and enter the draw process? (y/n): "):
            self.rule_config.confirm()
            print("Rules confirmed. You can now run the draw (option 7).")
        else:
            self.rule_config.reset()
            print("Rule configuration cancelled.")

    def adjust_prize_order(self):
        if not self.rule_config.prizes:
            print("No prizes configured yet.")
            return
        print(self.rule_config.summary_text())
        total = len(self.rule_config.prizes)
        source = self._ask_int_in_range("Prize position to move: ", 1, total)
        target = self._ask_int_in_range("New position: ", 1, total)
        self.rule_config.move_prize(source, target)
        print("Prize order updated.")
        print(self.rule_config.summary_text())
        print("Note: rules must be confirmed again before drawing.")

    # ----- draw and results -----

    def run_draw(self):
        if not self._require_employees():
            return
        if not self.rule_config.confirmed:
            print("Rules are not confirmed. Please configure and confirm rules first (option 5).")
            return
        prizes = self.rule_config.engine_prizes()
        print("Starting lottery draw...")
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.\n")
        self.display.display_results()

    def view_results(self):
        if not self._require_draw():
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self._require_draw():
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self._require_draw():
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")

    # ----- helpers -----

    def _require_employees(self):
        if not self.employee_manager.is_loaded():
            print("No employee list loaded. Please import an employee list first (option 1).")
            return False
        return True

    def _require_draw(self):
        if not self.has_draw:
            print("No draw has been executed yet. Please run the draw first (option 7).")
            return False
        return True

    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            sys.exit(0)

    def _ask_yes_no(self, prompt):
        while True:
            answer = self._input(prompt).lower()
            if answer in ("y", "yes"):
                return True
            if answer in ("n", "no"):
                return False
            print("Please enter y or n.")

    def _ask_positive_int(self, prompt):
        while True:
            text = self._input(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter a positive integer.")
                continue
            if value > 0:
                return value
            print("Please enter a positive integer.")

    def _ask_int(self, prompt):
        while True:
            try:
                return int(self._input(prompt))
            except ValueError:
                print("Please enter an integer.")

    def _ask_int_in_range(self, prompt, low, high):
        while True:
            value = self._ask_int(prompt)
            if low <= value <= high:
                return value
            print(f"Please enter a value between {low} and {high}.")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
