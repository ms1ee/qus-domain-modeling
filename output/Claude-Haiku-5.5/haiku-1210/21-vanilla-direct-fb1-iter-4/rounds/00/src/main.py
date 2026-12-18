"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.lottery_config import LotteryConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.console import enable_ansi  # noqa: E402


MAIN_MENU = """
========= Cheng Qingdao District 1 Lottery System =========
1. Import employee list
2. View employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and run draw
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
"""

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


class LotteryApp:
    """Interactive controller that wires all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        enable_ansi()
        while True:
            print(MAIN_MENU)
            choice = input("Select an option: ").strip()
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                if self._require_employees():
                    self.employee_manager.print_statistics()
            elif choice == "3":
                self.preview_employees()
            elif choice == "4":
                self.query_employee()
            elif choice == "5":
                self.configure_and_draw()
            elif choice == "6":
                self.display.display_results()
            elif choice == "7":
                self.show_fairness_report()
            elif choice == "8":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    def _require_employees(self):
        if not self.employee_manager.get_employees():
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Employee management
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = input("Enter the employee file path (CSV/TXT): ").strip().strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Imported {count} employee record(s) successfully.")
        self.employee_manager.print_statistics()

    def preview_employees(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: 1) ascending  2) descending [1]: ").strip()
        descending = order == "2"
        self.employee_manager.print_preview(descending=descending)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print("Employee details:")
            print(f"  Name: {employee['name']}")
            print(f"  Employee ID: {employee['employee_id']}")
            print(f"  Department: {employee['employee_id'][:2]}")
            print(f"  Participation points: {employee['score']}")
            print(f"  Length of employment: {employee['tenure']} month(s)")

    # ------------------------------------------------------------------ #
    # Lottery configuration and execution
    # ------------------------------------------------------------------ #
    def configure_and_draw(self):
        if not self._require_employees():
            return
        while True:
            self._print_prizes()
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("4. Finish configuration and review rules")
            print("0. Back to main menu")
            choice = input("Select an option: ").strip()
            if choice == "1":
                self._add_prize_interactive()
            elif choice == "2":
                self._remove_prize_interactive()
            elif choice == "3":
                self._reorder_prizes_interactive()
            elif choice == "4":
                if self.config.is_empty():
                    print("Please add at least one prize before running the draw.")
                    continue
                print(self.config.format_summary())
                if self.config.has_repeat_risk():
                    print("WARNING: Repeated winners are possible. "
                          "The same employee may receive more than one prize.")
                confirm = input("Confirm and start the draw? (y/n): ").strip().lower()
                if confirm == "y":
                    self._run_draw()
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_prizes(self):
        prizes = self.config.get_prizes()
        print("\nCurrent prize configuration:")
        if not prizes:
            print("  (no prizes configured)")
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                  f"weight: {LotteryConfig.WEIGHT_RULES[prize['weight_rule']]} | "
                  f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}")
        print()

    def _add_prize_interactive(self):
        name = input("Prize name: ").strip()
        quantity_text = input("Number of items (positive integer): ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weight rule:")
        print("  1. Uniform weighting (equal chance)")
        print("  2. Points-based weighting (proportional to participation points)")
        print("  3. Tenure-based weighting (proportional to length of employment)")
        weight_rule = WEIGHT_CHOICES.get(input("Select weight rule (1/2/3): ").strip())
        if weight_rule is None:
            print("Invalid weight rule selection.")
            return
        dup_text = input("Allow repeated wins? (y/n): ").strip().lower()
        if dup_text not in ("y", "n"):
            print("Please answer 'y' or 'n'.")
            return
        try:
            self.config.add_prize(name, quantity, weight_rule, dup_text == "y")
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _remove_prize_interactive(self):
        self._print_prizes()
        try:
            index = int(input("Enter prize number to remove: ").strip())
            self.config.remove_prize(index - 1)
            print("Prize removed.")
        except (ValueError, IndexError) as exc:
            print(f"Error: invalid prize number. {exc if isinstance(exc, IndexError) else ''}".strip())

    def _reorder_prizes_interactive(self):
        self._print_prizes()
        try:
            source = int(input("Enter the prize number to move: ").strip())
            target = int(input("Enter the new position: ").strip())
            self.config.move_prize(source - 1, target - 1)
            print("Prize order updated.")
        except (ValueError, IndexError):
            print("Error: invalid prize number or position.")

    def _run_draw(self):
        prizes = self.config.get_prizes()
        employees = self.employee_manager.get_employees()
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("\nDraw completed.")
        self.display.display_results()

    # ------------------------------------------------------------------ #
    # Results and reports
    # ------------------------------------------------------------------ #
    def show_fairness_report(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employee_manager.get_employees())

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("No draw results available. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_manager.get_employees())
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
