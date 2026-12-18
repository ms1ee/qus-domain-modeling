"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import WEIGHT_RULES, RuleConfig  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show statistics
3. Preview employees (top 10 by tenure)
4. Query employee by ID
5. Configure lottery rules
6. Run lottery
7. View draw results
8. Show fairness report
9. Save results and fairness report
0. Exit
"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive console application wiring all modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.confirmed_prizes = None

    @staticmethod
    def _ask(prompt):
        return input(prompt).strip()

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.show_fairness_report,
            "9": self.save_outputs,
        }
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye.")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except (ValueError, OSError) as exc:
                print(f"Error: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                break

    # ------------------------------------------------------ employee handling
    def import_employees(self):
        path = self._ask("Enter the path of the employee file (CSV/TXT): ")
        employees = self.manager.import_file(path)
        print(f"Import successful: {len(employees)} employees loaded.")
        self.show_statistics()

    def _require_employees(self):
        if not self.manager.employees:
            print("No employee data loaded. Please import the employee list first.")
            return False
        return True

    def show_statistics(self):
        if not self._require_employees():
            return
        stats = self.manager.compute_statistics()
        print(self.manager.format_statistics(stats))

    def preview_employees(self):
        if not self._require_employees():
            return
        order = self._ask("Sort by tenure: a = ascending, d = descending [a]: ").lower()
        ascending = order != "d"
        records = self.manager.preview(ascending=ascending, limit=10)
        print(self.manager.format_records(records))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = self._ask("Enter employee ID: ")
        emp = self.manager.query_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(self.manager.format_records([emp]))

    # -------------------------------------------------------- rule handling
    def _print_prizes(self):
        prizes = self.rules.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(
                f"  {index}. {prize['name']} | quantity: {prize['quantity']} | "
                f"weight: {WEIGHT_RULES[prize['weight_rule']]} | "
                f"repeat allowed: {'yes' if prize['allow_duplicate'] else 'no'}"
            )

    def _add_prize_interactive(self):
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            raise ValueError("Number of items must be a positive integer.")
        print("Weight rule: 1 = Uniform, 2 = Points-based, 3 = Tenure-based")
        weight_choice = self._ask("Choose weight rule (1/2/3): ")
        if weight_choice not in WEIGHT_CHOICES:
            raise ValueError("Invalid weight rule choice.")
        allow_text = self._ask("Allow repeated wins? (y/n): ").lower()
        if allow_text not in ("y", "n"):
            raise ValueError("Please answer y or n.")
        prize = self.rules.add_prize(
            name, quantity, WEIGHT_CHOICES[weight_choice], allow_text == "y"
        )
        print(f"Prize '{prize['name']}' added.")

    def configure_rules(self):
        while True:
            print("\nCurrent prizes (draw order):")
            self._print_prizes()
            print("Options: 1 = add prize, 2 = remove prize, 3 = change order, 4 = finish and review")
            choice = self._ask("Select: ")

            if choice == "1":
                try:
                    self._add_prize_interactive()
                except ValueError as exc:
                    print(f"Error: {exc}")
            elif choice == "2":
                index = self._read_index("Prize number to remove: ")
                if index is not None:
                    removed = self.rules.remove_prize(index)
                    print(f"Removed prize '{removed['name']}'.")
            elif choice == "3":
                index = self._read_index("Prize number to move: ")
                target = self._read_index("New position: ")
                if index is not None and target is not None:
                    self.rules.move_prize(index, target)
                    print("Draw order updated.")
            elif choice == "4":
                if not self.rules.prizes:
                    print("Please add at least one prize.")
                    continue
                print(self.rules.summary())
                confirm = self._ask("Confirm the rules and proceed to the draw? (y/n): ").lower()
                if confirm == "y":
                    self.confirmed_prizes = self.rules.get_prizes()
                    print("Rules confirmed. You can now run the lottery.")
                    return
            else:
                print("Invalid option.")

    def _read_index(self, prompt):
        text = self._ask(prompt)
        try:
            number = int(text)
        except ValueError:
            print("Error: Please enter a valid number.")
            return None
        if number < 1 or number > len(self.rules.prizes):
            print("Error: Number out of range.")
            return None
        return number - 1

    # --------------------------------------------------------- draw & output
    def run_draw(self):
        if not self._require_employees():
            return
        if not self.confirmed_prizes:
            print("Please configure and confirm the lottery rules first.")
            return
        prizes = [dict(prize) for prize in self.confirmed_prizes]
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\nLottery finished.")
        self.display.display_results()

    def view_results(self):
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self):
        if not self._require_employees():
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Report saved to: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
