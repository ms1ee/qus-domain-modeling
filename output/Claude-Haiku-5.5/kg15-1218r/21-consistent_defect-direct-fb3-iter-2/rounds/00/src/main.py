"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager, format_employee_table  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return "0"


class LotterySystem:
    """Command-line controller tying all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = []
        self.results = None

    def run(self):
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            print("\n=== Main Menu ===")
            print("1. Import employee list")
            print("2. Show employee summary statistics")
            print("3. Preview top 10 by tenure (ascending)")
            print("4. Preview top 10 by tenure (descending)")
            print("5. Query employee by ID")
            print("6. Configure rules and run lottery")
            print("7. View draw results")
            print("8. Show fairness report")
            print("9. Save results and fairness report to TXT")
            print("0. Exit")
            choice = ask("Select an option: ")

            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_summary()
            elif choice == "3":
                self.show_preview(descending=False)
            elif choice == "4":
                self.show_preview(descending=True)
            elif choice == "5":
                self.query_employee()
            elif choice == "6":
                self.configure_and_draw()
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
        path = ask("Enter employee file path (CSV/TXT): ").strip('"').strip("'")
        if not path:
            print("No file path entered.")
            return
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        except FileNotFoundError as exc:
            print(f"文件不存在：{exc}")
            return
        except ValueError as exc:
            print(f"文件读取失败：{exc}")
            return
        print(f"Import successful: {len(employees)} employees loaded.")
        self.show_summary()

    def show_summary(self):
        for line in self.manager.summary_lines():
            print(line)

    def show_preview(self, descending):
        if not self.manager.employees:
            print("Please import an employee list first.")
            return
        order = "descending" if descending else "ascending"
        print(f"=== Top 10 by tenure ({order}) ===")
        for line in format_employee_table(self.manager.preview(descending=descending)):
            print(line)

    def query_employee(self):
        if not self.manager.employees:
            print("Please import an employee list first.")
            return
        employee_id = ask("Enter employee ID: ")
        emp = self.manager.query(employee_id)
        if emp is None:
            print(f"No employee found with ID: {employee_id}")
            return
        for line in format_employee_table([emp]):
            print(line)

    def configure_and_draw(self):
        if not self.manager.employees:
            print("Please import an employee list first.")
            return
        prizes = RuleConfig(input_func=ask).configure()
        if prizes is None:
            print("Configuration cancelled.")
            return
        self.prizes = prizes
        self.results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(self.results)
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except KeyboardInterrupt:
        print("\nExited.")


if __name__ == "__main__":
    main()
