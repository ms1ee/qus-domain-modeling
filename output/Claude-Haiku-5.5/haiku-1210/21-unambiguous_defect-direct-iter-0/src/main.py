"""Entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. View employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results and fairness report to TXT
0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_lottery,
            "6": self.show_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except EOFError:
                print("\nInput closed. Exiting.")
                return
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            except ValueError as exc:
                print(f"Error: {exc}")

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def import_employees(self):
        path = input("Path to employee file (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            self.employees = self.manager.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("Import terminated. Previously loaded data (if any) is kept.")
            return
        print(f"Successfully imported {len(self.employees)} employees.")
        self.manager.print_statistics(self.employees)

    def show_statistics(self):
        if self._require_employees():
            self.manager.print_statistics(self.employees)

    def preview(self):
        if not self._require_employees():
            return
        order = input("Sort by tenure: 1) ascending  2) descending: ").strip()
        if order not in ("1", "2"):
            print("Invalid choice.")
            return
        self.manager.print_preview(self.employees, descending=(order == "2"))

    def query(self):
        if not self._require_employees():
            return
        employee_id = input("Employee ID: ").strip()
        record = self.manager.query(self.employees, employee_id)
        if record is None:
            print(f"No employee found with ID: {employee_id}")
            return
        print("\n==== Employee Record ====")
        print(f"Name: {record['name']}")
        print(f"Employee ID: {record['employee_id']}")
        print(f"Department: {record['employee_id'][:2]}")
        print(f"Participation points: {record['score']}")
        print(f"Length of employment: {record['tenure']} months")

    def run_lottery(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.run()
        if not prizes:
            return
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.display.display_results()
        print("\nDraw completed. Use option 7 for the fairness report or option 8 to save.")

    def show_results(self):
        self.display.display_results()

    def show_fairness(self):
        if self._require_employees():
            self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_employees():
            return
        path = self.display.save_report(self.employees)
        print(f"Results and fairness report saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
