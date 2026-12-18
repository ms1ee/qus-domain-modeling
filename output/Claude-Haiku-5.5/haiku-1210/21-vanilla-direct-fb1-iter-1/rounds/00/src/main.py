"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_config import LotteryConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import EmployeeFileError  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules
6. Start lottery
7. View draw results
8. Show fairness report
9. Save results to TXT
0. Exit
"""


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt, minimum=1):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("Please enter an integer.")
            continue
        if value < minimum:
            print(f"Please enter a value >= {minimum}.")
            continue
        return value


def ask_yes_no(prompt):
    while True:
        text = ask(prompt).lower()
        if text in ("y", "yes"):
            return True
        if text in ("n", "no"):
            return False
        print("Please enter y or n.")


class LotteryApp:
    """Interactive controller tying together all modules."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.config = LotteryConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        while True:
            print(MENU)
            choice = ask("Select an option: ")
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview()
            elif choice == "4":
                self.query()
            elif choice == "5":
                self.configure_rules()
            elif choice == "6":
                self.start_lottery()
            elif choice == "7":
                self.view_results()
            elif choice == "8":
                self.show_fairness()
            elif choice == "9":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    def import_employees(self):
        path = ask("Enter the path of the employee file (CSV/TXT): ").strip('"')
        try:
            count = self.manager.load_file(path)
        except EmployeeFileError as exc:
            print(f"导入失败：{exc}（导入已终止）")
            return
        self.results = None
        self.display.set_results({})
        print(f"Imported {count} employee record(s) successfully.")
        print(self.manager.format_statistics())

    def show_statistics(self):
        print(self.manager.format_statistics())

    def preview(self):
        if not self.manager.has_data():
            print("Please import an employee list first.")
            return
        order = ask("Sort by length of employment: 1) ascending  2) descending: ")
        ascending = order != "2"
        records = self.manager.preview(ascending=ascending)
        print(self.manager.format_records(records))

    def query(self):
        if not self.manager.has_data():
            print("Please import an employee list first.")
            return
        employee_id = ask("Enter employee ID: ")
        record = self.manager.query_by_id(employee_id)
        if record is None:
            print(f"No employee found with ID: {employee_id}")
        else:
            print(self.manager.format_records([record]))

    def configure_rules(self):
        while True:
            print("\n----- Lottery Rule Configuration -----")
            print("1. Add prize")
            print("2. Show rule summary")
            print("3. Change prize order")
            print("4. Remove prize")
            print("0. Back")
            choice = ask("Select an option: ")
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                print(self.config.summary())
            elif choice == "3":
                self.move_prize()
            elif choice == "4":
                self.remove_prize()
            elif choice == "0":
                break
            else:
                print("Invalid option, please try again.")

    def add_prize(self):
        if len(self.config.prizes) >= LotteryConfig.MAX_PRIZES:
            print(f"A maximum of {LotteryConfig.MAX_PRIZES} prizes is allowed.")
            return
        name = ask("Prize name: ")
        quantity = ask_int("Number of items: ")
        print("Weighting rule:")
        print("  1. Uniform weighting (every employee has an equal chance)")
        print("  2. Points-based weighting (probability proportional to participation points)")
        print("  3. Tenure-based weighting (probability proportional to length of employment)")
        choice = ask("Select weighting rule (1/2/3): ")
        while choice not in WEIGHT_CHOICES:
            choice = ask("Please select 1, 2 or 3: ")
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize? (y/n): ")
        try:
            self.config.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _show_prize_list(self):
        prizes = self.config.prizes
        if not prizes:
            print("No prizes configured.")
            return False
        for index, prize in enumerate(prizes, start=1):
            print(f"  {index}. {prize['name']} (quantity {prize['quantity']})")
        return True

    def move_prize(self):
        if not self._show_prize_list():
            return
        from_pos = ask_int("Move prize from position: ")
        to_pos = ask_int("To position: ")
        try:
            self.config.move_prize(from_pos - 1, to_pos - 1)
            print("Prize order updated.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def remove_prize(self):
        if not self._show_prize_list():
            return
        position = ask_int("Remove prize at position: ")
        try:
            self.config.remove_prize(position - 1)
            print("Prize removed.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def start_lottery(self):
        if not self.manager.has_data():
            print("Please import an employee list first.")
            return
        if not self.config.prizes:
            print("Please configure at least one prize first.")
            return
        print(self.config.summary())
        if not ask_yes_no("Confirm and start the draw? (y/n): "):
            print("Draw cancelled.")
            return
        employees = self.manager.employees
        self.results = self.engine.execute_lottery(employees, self.config.prizes)
        self.display.set_results(self.results)
        print("Draw completed.")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("No draw results yet.")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if self.results is None:
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")


if __name__ == "__main__":
    main()
