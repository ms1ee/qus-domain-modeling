"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View statistics
3. Preview / query employees
4. Configure rules and run lottery
5. View last results
6. Save results to TXT
0. Exit
"""


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.last_employees: list[dict] = []
        self.has_results = False

    def run(self) -> None:
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.run_lottery,
            "5": self.view_results,
            "6": self.save_results,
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
            handler()

    def import_employees(self) -> None:
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        print(f"Import successful: {count} employee record(s) loaded.")

    def show_statistics(self) -> None:
        if not self.manager.employees:
            print("Please import an employee list first.")
            return
        for line in self.manager.summary_lines():
            print(line)

    def preview_employees(self) -> None:
        if not self.manager.employees:
            print("Please import an employee list first.")
            return
        print("1. Preview by length of employment (ascending)")
        print("2. Preview by length of employment (descending)")
        print("3. Query employee by ID")
        choice = input("Select an option: ").strip()
        if choice in ("1", "2"):
            rows = self.manager.preview(descending=(choice == "2"))
            print(f"Top {len(rows)} records:")
            for i, e in enumerate(rows, start=1):
                print(f"  {i}. {e['name']} | ID: {e['employee_id']} | "
                      f"Points: {e['score']} | Tenure: {e['tenure']} months")
        elif choice == "3":
            employee_id = input("Enter employee ID: ").strip()
            e = self.manager.query_by_id(employee_id)
            if e is None:
                print("No employee found with this ID.")
            else:
                print(f"Name: {e['name']} | ID: {e['employee_id']} | "
                      f"Points: {e['score']} | Tenure: {e['tenure']} months")
        else:
            print("Invalid option.")

    def run_lottery(self) -> None:
        employees = self.manager.employees
        if not employees:
            print("Please import an employee list first.")
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not configurator.show_summary_and_confirm():
            print("Draw cancelled.")
            return
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.last_employees = employees
        self.has_results = True
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self) -> None:
        if not self.has_results:
            print("No draw results available. Run a lottery first.")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.last_employees)

    def save_results(self) -> None:
        if not self.has_results:
            print("No draw results available. Run a lottery first.")
            return
        path = self.display.save_report(self.last_employees)
        print(f"Results saved to: {path}")


def main() -> None:
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")


if __name__ == "__main__":
    main()
