"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfig, MAX_PRIZES, WEIGHT_RULE_LABELS  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

WEIGHT_CHOICES = {
    "1": "equal",
    "2": "score",
    "3": "tenure",
}


def ask(prompt):
    return input(prompt).strip()


def ask_positive_int(prompt):
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
            if value > 0:
                return value
        except ValueError:
            pass
        print("Please enter a positive integer.")


def ask_yes_no(prompt):
    while True:
        raw = ask(prompt).lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("", "n", "no"):
            return False
        print("Please answer y or n.")


def print_employee_table(employees):
    print(f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<8}"
          f"{'Points':>8}{'Tenure(m)':>11}")
    for index, employee in enumerate(employees, start=1):
        print(f"  {index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
              f"{employee['department']:<8}{employee['score']:>8}{employee['tenure']:>11}")


class LotteryApp:
    """Interactive menu-driven application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        menu = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_prizes,
            "6": self.run_lottery,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_results,
        }
        while True:
            self.print_menu()
            choice = ask("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                break
            action = menu.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            try:
                action()
            except KeyboardInterrupt:
                print("\nOperation cancelled.")
            except Exception as exc:  # keep the application running on unexpected errors
                print(f"Error: {exc}")

    @staticmethod
    def print_menu():
        print("\n=== Cheng Qingdao District 1 Lottery System ===")
        print("1. Import employee list")
        print("2. Employee statistics")
        print("3. Preview records (top 10 by length of employment)")
        print("4. Query employee by ID")
        print("5. Configure lottery prizes")
        print("6. Run lottery")
        print("7. View draw results")
        print("8. View fairness report")
        print("9. Save results and report to TXT")
        print("0. Exit")

    def import_employees(self):
        print("File format (CSV/text): name,employee_id,participation_points,tenure_months")
        path = ask("Enter the path of the employee list file: ")
        if not path:
            print("No file path given.")
            return
        try:
            count = self.employee_manager.import_from_file(path)
        except FileNotFoundError as exc:
            print(f"\u6587\u4ef6\u4e0d\u5b58\u5728\uff1a{exc}")
            return
        except EmployeeImportError as exc:
            print(str(exc))
            return
        except ValueError as exc:
            print(str(exc))
            return
        print(f"Imported {count} records successfully.")
        self.show_statistics()

    def show_statistics(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        self.employee_manager.display_statistics()

    def preview_records(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        order = ask("Sort by length of employment (asc/desc) [desc]: ").lower() or "desc"
        if order not in ("asc", "desc"):
            print("Invalid order, using desc.")
            order = "desc"
        preview = self.employee_manager.get_preview(order=order, limit=10)
        print(f"\nTop {len(preview)} records sorted by length of employment ({order}):")
        print_employee_table(preview)

    def query_employee(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        employee_id = ask("Enter employee ID: ")
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print(f"Employee ID {employee_id} not found.")
            return
        print("\n=== Employee Details ===")
        print(f"Name: {employee['name']}")
        print(f"Employee ID: {employee['employee_id']}")
        print(f"Department: {employee['department']}")
        print(f"Participation points: {employee['score']}")
        print(f"Length of employment (months): {employee['tenure']}")

    def configure_prizes(self):
        while True:
            print("\n=== Prize Configuration ===")
            print("1. Add prize")
            print("2. Remove prize")
            print("3. Adjust prize order")
            print("4. Show prize list")
            print("0. Back")
            choice = ask("Select an option: ")
            if choice == "0":
                return
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.remove_prize()
            elif choice == "3":
                self.move_prize()
            elif choice == "4":
                self.show_prizes()
            else:
                print("Invalid option, please try again.")

    def show_prizes(self):
        if self.rule_config.is_empty():
            print("No prizes configured.")
            return
        print(self.rule_config.summary_text(len(self.employees)))

    def add_prize(self):
        if len(self.rule_config.get_prizes()) >= MAX_PRIZES:
            print(f"A maximum of {MAX_PRIZES} prizes is allowed.")
            return
        name = ask("Prize name: ")
        quantity = ask_positive_int("Number of items: ")
        print("Weight rule:")
        for key, rule in WEIGHT_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        print("  For uniform: equal chance. Points: probability proportional to points. "
              "Tenure: probability proportional to length of employment.")
        choice = ask("Select weight rule [1-3]: ")
        if choice not in WEIGHT_CHOICES:
            print("Invalid weight rule.")
            return
        allow_duplicate = ask_yes_no("Allow repeated wins for this prize? [y/N]: ")
        try:
            self.rule_config.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
        except ValueError as exc:
            print(str(exc))
            return
        print("Prize added.")

    def remove_prize(self):
        prizes = self.rule_config.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self.show_prizes()
        index = ask_positive_int("Enter prize number to remove: ") - 1
        try:
            removed = self.rule_config.remove_prize(index)
            print(f"Removed prize: {removed['name']}")
        except ValueError as exc:
            print(str(exc))

    def move_prize(self):
        prizes = self.rule_config.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to adjust order.")
            return
        self.show_prizes()
        source = ask_positive_int("Enter prize number to move: ") - 1
        target = ask_positive_int("Enter new position: ") - 1
        try:
            self.rule_config.move_prize(source, target)
            print("Prize order updated.")
        except ValueError as exc:
            print(str(exc))

    def run_lottery(self):
        if not self.employees:
            print("No employee data loaded. Please import an employee list first.")
            return
        if self.rule_config.is_empty():
            print("Please configure at least one prize first.")
            return
        print(self.rule_config.summary_text(len(self.employees)))
        if not ask_yes_no("Confirm and start the draw? [y/N]: "):
            print("Draw cancelled.")
            return
        self.results = self.engine.execute_lottery(self.employees, self.rule_config.get_prizes())
        self.display.set_results(self.results)
        print("Draw completed. Use options 7-9 to view or save the results.")

    def view_results(self):
        if not self.results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.results:
            print("No draw results available. Please run the lottery first.")
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self.results:
            print("No draw results available. Please run the lottery first.")
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
