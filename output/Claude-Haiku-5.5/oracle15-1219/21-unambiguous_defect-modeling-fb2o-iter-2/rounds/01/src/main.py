"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import (
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_DESCRIPTIONS,
    RuleConfigError,
    RuleConfigurator,
)


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            self.print_menu()
            choice = self.ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    @staticmethod
    def print_menu():
        print()
        print("==== Cheng Qingdao District 1 Lottery System ====")
        print("1. Import employee list")
        print("2. View employee list summary")
        print("3. Preview top 10 by length of employment")
        print("4. Query employee by ID")
        print("5. Configure lottery rules and draw")
        print("6. View draw results")
        print("7. View fairness report")
        print("8. Save results and report to TXT")
        print("0. Exit")

    @staticmethod
    def ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            print("Goodbye.")
            sys.exit(0)

    def import_employees(self):
        path = self.ask("Enter the path of the employee CSV/text file: ")
        if not path:
            print("No file path given.")
            return
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. The previous employee list (if any) is unchanged.")
            return
        print(f"Import successful: {count} employee(s) loaded.")
        print(self.employee_manager.summary_text())

    def show_summary(self):
        print(self.employee_manager.summary_text())

    def preview_employees(self):
        if not self.employee_manager.is_loaded():
            print("No employee list loaded.")
            return
        print("1. Ascending  2. Descending")
        choice = self.ask("Select sort order: ")
        if choice == "1":
            order = "asc"
        elif choice == "2":
            order = "desc"
        else:
            print("Invalid option.")
            return
        print(self.employee_manager.preview_text(order))

    def query_employee(self):
        if not self.employee_manager.is_loaded():
            print("No employee list loaded.")
            return
        employee_id = self.ask("Enter employee ID: ")
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
        else:
            print(EmployeeManager.format_employee(emp))

    def configure_and_draw(self):
        if not self.employee_manager.is_loaded():
            print("Please import an employee list before configuring the lottery.")
            return
        while True:
            print()
            print("-- Prize configuration --")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Change prize order")
            print("4. Show current prizes")
            print("5. Finish configuration and review")
            print("0. Back to main menu")
            choice = self.ask("Select an option: ")
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.reorder_prizes()
            elif choice == "4":
                self.show_prizes()
            elif choice == "5":
                if self.review_and_confirm():
                    return
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def add_prize(self):
        if self.rules.total_prizes >= RuleConfigurator.MAX_PRIZES:
            print(f"A maximum of {RuleConfigurator.MAX_PRIZES} prizes is allowed.")
            return
        name = self.ask("Prize name: ")
        quantity_text = self.ask("Number of items (positive integer): ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Number of items must be a positive integer.")
            return
        print("Weighting rule:")
        for key, rule in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_DESCRIPTIONS[rule]}")
        print("  (Uniform: equal chance; Points: probability proportional to points; "
              "Tenure: probability proportional to months of employment)")
        rule = WEIGHT_RULE_CHOICES.get(self.ask("Select weighting rule: "))
        if rule is None:
            print("Invalid weighting rule.")
            return
        repeat_text = self.ask("Allow repeated wins for this prize? (y/n): ").lower()
        if repeat_text not in ("y", "n", "yes", "no"):
            print("Please answer y or n.")
            return
        try:
            self.rules.add_prize(name, quantity, rule, repeat_text in ("y", "yes"))
            print("Prize added.")
        except RuleConfigError as exc:
            print(f"Error: {exc}")

    def remove_prize(self):
        self.show_prizes()
        if self.rules.total_prizes == 0:
            return
        number = self.ask("Enter prize number to remove: ")
        try:
            removed = self.rules.remove_prize(int(number) - 1)
            print(f"Removed prize: {removed['name']}")
        except (ValueError, RuleConfigError):
            print("Invalid prize number.")

    def reorder_prizes(self):
        self.show_prizes()
        if self.rules.total_prizes < 2:
            print("At least two prizes are required to change the order.")
            return
        try:
            source = int(self.ask("Enter prize number to move: ")) - 1
            target = int(self.ask("Enter new position: ")) - 1
            self.rules.move_prize(source, target)
            print("Prize order updated.")
        except (ValueError, RuleConfigError):
            print("Invalid prize number or position.")

    def show_prizes(self):
        print(self.rules.summary_text())

    def review_and_confirm(self):
        """Show the rule summary and start the draw after confirmation. Returns True if drawn."""
        if self.rules.total_prizes == 0:
            print("No prizes configured.")
            return False
        print(self.rules.summary_text())
        answer = self.ask("Confirm the rules and start the draw? (y/n): ").lower()
        if answer not in ("y", "yes"):
            print("Draw cancelled. You can keep editing the configuration.")
            return False
        try:
            self.rules.confirm()
        except RuleConfigError as exc:
            print(f"Error: {exc}")
            return False
        self.run_draw()
        return True

    def run_draw(self):
        prizes = self.rules.get_prizes()
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        print()
        print("Draw completed.")
        self.display.display_results()
        print()
        self.display.display_fairness_report(self.employee_manager.employees)

    def view_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if not self.display.has_results():
            print("No draw results yet. Run the lottery first.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except KeyboardInterrupt:
        print()
        print("Interrupted. Goodbye.")


if __name__ == "__main__":
    main()
