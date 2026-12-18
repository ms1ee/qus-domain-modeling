"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleConfigError, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402


WEIGHT_OPTIONS = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            return "0"

    def _ask_positive_int(self, prompt):
        while True:
            value = self._ask(prompt)
            if value.isdigit() and int(value) > 0:
                return int(value)
            print("Please enter a positive integer.")

    def _ask_yes_no(self, prompt):
        while True:
            value = self._ask(prompt + " (y/n): ").lower()
            if value in ("y", "yes"):
                return True
            if value in ("n", "no"):
                return False
            print("Please enter y or n.")

    @property
    def employees(self):
        return self.employee_manager.employees

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        print("Cheng Qingdao District 1 Lottery System")
        while True:
            print("\n----- Main Menu -----")
            print("1. Import employee list")
            print("2. Show employee summary")
            print("3. Preview / query employees")
            print("4. Configure prizes and run draw")
            print("5. View draw results")
            print("6. View fairness report")
            print("7. Save report (TXT)")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.employee_manager.print_summary()
            elif choice == "3":
                self.preview_menu()
            elif choice == "4":
                self.configure_and_draw()
            elif choice == "5":
                self.display.display_results()
            elif choice == "6":
                self.show_fairness()
            elif choice == "7":
                self.save_files()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------
    # Employee management
    # ------------------------------------------------------------------
    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        try:
            self.employee_manager.import_file(path)
        except (EmployeeImportError, FileNotFoundError, ValueError) as error:
            print(f"导入失败：{error}")
            return
        print(f"成功导入 {len(self.employees)} 条员工记录。")
        self.employee_manager.print_summary()

    def preview_menu(self):
        if not self.employees:
            print("No employee data loaded. Please import first.")
            return
        print("a. Top 10 by tenure (descending)")
        print("b. Top 10 by tenure (ascending)")
        print("c. Query by employee ID")
        choice = self._ask("Select: ").lower()
        if choice == "a":
            self.employee_manager.print_preview("desc")
        elif choice == "b":
            self.employee_manager.print_preview("asc")
        elif choice == "c":
            employee_id = self._ask("Employee ID: ")
            record = self.employee_manager.query_by_id(employee_id)
            if record is None:
                print("No employee found with this ID.")
            else:
                print(
                    f"Name: {record['name']} | ID: {record['employee_id']} | "
                    f"Points: {record['score']} | Tenure: {record['tenure']} months"
                )
        else:
            print("Invalid option.")

    # ------------------------------------------------------------------
    # Rule configuration and draw
    # ------------------------------------------------------------------
    def configure_and_draw(self):
        if not self.employees:
            print("No employee data loaded. Please import first.")
            return
        if not self._configure_prizes():
            print("Configuration cancelled.")
            return

        print()
        print(self.rules.summary_text())
        if self.rules.has_repeat_risk():
            print("WARNING: Repeated winners are allowed for at least one prize. "
                  "The same employee may win more than one prize.")
        if not self._ask_yes_no("Confirm and start the draw"):
            print("Draw cancelled.")
            return

        try:
            results = self.engine.execute_lottery(self.employees, self.rules.prizes)
        except ValueError as error:
            print(f"Draw failed: {error}")
            return
        self.display.set_results(results)
        print("Draw completed.")
        self.display.display_results()

    def _configure_prizes(self):
        """Return True when the user confirms the rules, False to cancel."""
        while True:
            print()
            print(self.rules.summary_text())
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Confirm rules")
            print("0. Cancel")
            choice = self._ask("Select: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                if self.rules.total_prizes() == 0:
                    print("Please add at least one prize.")
                    continue
                return True
            elif choice == "0":
                self.rules.clear()
                return False
            else:
                print("Invalid option.")

    def _add_prize(self):
        if self.rules.total_prizes() >= 5:
            print("Maximum of 5 prizes reached.")
            return
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Number of items: ")
        print("Weighting rule:")
        print("  1. Uniform weighting (every employee equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        weight_rule = None
        while weight_rule is None:
            option = self._ask("Select 1-3: ")
            weight_rule = WEIGHT_OPTIONS.get(option)
            if weight_rule is None:
                print("Please enter 1, 2 or 3.")
        allow_duplicate = self._ask_yes_no("Allow repeated wins for this prize")
        try:
            self.rules.add_prize(name, quantity, weight_rule, allow_duplicate)
            print(f"Prize added ({WEIGHT_RULE_LABELS[weight_rule]}).")
        except RuleConfigError as error:
            print(f"Invalid prize: {error}")

    def _remove_prize(self):
        prizes = self.rules.prizes
        if not prizes:
            print("No prizes to remove.")
            return
        index = self._ask_index("Prize number to remove: ", len(prizes))
        if index is None:
            return
        removed = self.rules.remove_prize(index)
        print(f"Removed prize '{removed['name']}'.")

    def _reorder_prizes(self):
        prizes = self.rules.prizes
        if len(prizes) < 2:
            print("At least two prizes are required to change order.")
            return
        source = self._ask_index("Prize number to move: ", len(prizes))
        if source is None:
            return
        target = self._ask_index("New position: ", len(prizes))
        if target is None:
            return
        self.rules.move_prize(source, target)
        print("Prize order updated.")

    def _ask_index(self, prompt, size):
        value = self._ask(prompt)
        if value.isdigit() and 1 <= int(value) <= size:
            return int(value) - 1
        print("Invalid prize number.")
        return None

    # ------------------------------------------------------------------
    # Reports
    # ------------------------------------------------------------------
    def show_fairness(self):
        if not self.display.has_results():
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_files(self):
        if not self.display.has_results():
            print("No draw results available. Please run a draw first.")
            return
        report_path = self.display.save_report(self.employees)
        results_path = self.display.save_results()
        print(f"Report saved to: {report_path}")
        print(f"Results saved to: {results_path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
