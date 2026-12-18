"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, RuleError, WEIGHT_RULE_OPTIONS, MAX_PRIZES  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402
from utils.console import ask, ask_int, ask_yes_no, print_table  # noqa: E402


class LotterySystem:
    """Interactive controller that wires the lottery modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _employees_loaded(self):
        if not self.employee_manager.employees:
            print("Please import the employee list first (menu option 1).")
            return False
        return True

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            print("\nMain Menu")
            print("1. Import employee list")
            print("2. View employee statistics")
            print("3. Preview / query employees")
            print("4. Configure lottery rules and draw")
            print("5. View draw results")
            print("6. View fairness report")
            print("7. Save results and report to TXT")
            print("0. Exit")
            choice = ask("Select an option: ")

            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview_employees()
            elif choice == "4":
                self.configure_rules_and_draw()
            elif choice == "5":
                self.view_results()
            elif choice == "6":
                self.view_fairness_report()
            elif choice == "7":
                self.save_results()
            elif choice == "0":
                print("Goodbye.")
                break
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # Employee management
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = ask("Enter the employee file path (CSV/TXT): ")
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"Successfully imported {count} employee(s).")
        self.show_statistics()

    def show_statistics(self):
        if not self._employees_loaded():
            return
        self.employee_manager.print_statistics()

    def preview_employees(self):
        if not self._employees_loaded():
            return
        choice = ask("Sort by tenure: 1) ascending  2) descending [default 2]: ")
        order = "asc" if choice == "1" else "desc"
        records = self.employee_manager.preview(order=order, limit=10)
        label = "ascending" if order == "asc" else "descending"
        print(f"\nTop {len(records)} records sorted by tenure ({label}):")
        rows = [
            [i, e["name"], e["employee_id"], e["score"], e["tenure"]]
            for i, e in enumerate(records, start=1)
        ]
        print_table(["No.", "Name", "Employee ID", "Points", "Tenure(months)"], rows)

        query = ask("Enter an employee ID to query (leave blank to skip): ")
        if query:
            employee = self.employee_manager.find_by_id(query)
            if employee is None:
                print(f"No employee found with ID '{query}'.")
            else:
                print(
                    f"Name: {employee['name']} | ID: {employee['employee_id']} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
                )

    # ------------------------------------------------------------------ #
    # Rule configuration and draw
    # ------------------------------------------------------------------ #
    def configure_rules_and_draw(self):
        if not self._employees_loaded():
            return
        while True:
            print("\nRule Configuration Menu")
            print("1. Add prize")
            print("2. Adjust prize order")
            print("3. Delete prize")
            print("4. View rule summary")
            print("5. Confirm rules and start draw")
            print("0. Back to main menu")
            choice = ask("Select an option: ")

            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.adjust_prize_order()
            elif choice == "3":
                self.delete_prize()
            elif choice == "4":
                self.print_rule_summary()
            elif choice == "5":
                if self.confirm_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def add_prize(self):
        if len(self.rule_config.prizes) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes can be configured.")
            return
        name = ask("Prize name: ")
        quantity = ask_int("Number of items (positive integer): ", min_value=1)
        print("Weight rules:")
        for idx, (_, label) in enumerate(WEIGHT_RULE_OPTIONS, start=1):
            print(f"  {idx}. {label}")
        print("  (Uniform: equal chance; Points: probability proportional to points;")
        print("   Tenure: probability proportional to months of employment.)")
        rule_idx = ask_int("Select weight rule [1-3]: ", min_value=1, max_value=3)
        weight_rule = WEIGHT_RULE_OPTIONS[rule_idx - 1][0]
        allow_duplicate = ask_yes_no("Allow repeated wins across prizes? (y/n): ")
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except RuleError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize '{name.strip()}' added.")

    def adjust_prize_order(self):
        prizes = self.rule_config.prizes
        if len(prizes) < 2:
            print("At least two prizes are required to change the order.")
            return
        self.print_prize_list()
        src = ask_int("Prize number to move: ", min_value=1, max_value=len(prizes))
        dst = ask_int("New position: ", min_value=1, max_value=len(prizes))
        self.rule_config.move_prize(src - 1, dst - 1)
        print("Prize order updated.")
        self.print_prize_list()

    def delete_prize(self):
        prizes = self.rule_config.prizes
        if not prizes:
            print("No prizes configured.")
            return
        self.print_prize_list()
        idx = ask_int("Prize number to delete: ", min_value=1, max_value=len(prizes))
        removed = self.rule_config.remove_prize(idx - 1)
        print(f"Prize '{removed['name']}' deleted.")

    def print_prize_list(self):
        for line in self.rule_config.prize_list_lines():
            print(line)

    def print_rule_summary(self):
        print()
        for line in self.rule_config.summary_lines():
            print(line)

    def confirm_and_draw(self):
        if not self.rule_config.prizes:
            print("Please add at least one prize before drawing.")
            return False
        self.print_rule_summary()
        if not ask_yes_no("Confirm the rules and start the draw? (y/n): "):
            print("Draw cancelled.")
            return False
        prizes = self.rule_config.get_prizes()
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        print("\nDraw completed. Use menu options 5-7 to view or save the results.")
        return True

    # ------------------------------------------------------------------ #
    # Results, verification and saving
    # ------------------------------------------------------------------ #
    def view_results(self):
        if not self.display.has_results():
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.display.has_results():
            print("No draw results available. Please run a draw first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.display.has_results():
            print("No draw results to save. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the system.")


if __name__ == "__main__":
    main()
