"""Entry point: Cheng Qingdao District 1 Lottery System (command line)."""

import sys

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import LotteryRuleConfigurator
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee statistics
3. Preview employees (top 10 by length of employment)
4. Query employee by ID
5. Configure prizes and run lottery
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = LotteryRuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.employee_manager.print_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\nOperation interrupted.")
            except Exception as exc:  # keep the program running on unexpected errors
                print(f"Error: {exc}")

    def import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止。")
            return
        print(f"Successfully imported {count} employees.")
        self.employee_manager.print_summary()

    def preview_employees(self):
        if not self.employee_manager.employees:
            print("No employee data loaded.")
            return
        order = input("Sort order (asc/desc) [asc]: ").strip().lower() or "asc"
        if order not in ("asc", "desc"):
            print("Invalid sort order.")
            return
        rows = self.employee_manager.preview(order)
        print(f"\nTop {len(rows)} records by length of employment ({order}):")
        print(f"{'Name':<16}{'Employee ID':<14}{'Points':<10}{'Tenure(mo)':<12}")
        for emp in rows:
            print(f"{emp['name']:<16}{emp['employee_id']:<14}{emp['score']:<10}{emp['tenure']:<12}")

    def query_employee(self):
        if not self.employee_manager.employees:
            print("No employee data loaded.")
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.employee_manager.query(employee_id)
        if emp is None:
            print("Employee not found.")
            return
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {emp['employee_id'][:2]}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment (months): {emp['tenure']}")

    def run_lottery(self):
        employees = self.employee_manager.employees
        if not employees:
            print("Please import an employee list first.")
            return
        prizes = self.configurator.configure()
        if prizes is None:
            return
        print("\nStarting draw...")
        self.results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.results)
        print("Draw completed.")

    def view_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_results()

    def view_fairness(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if self.results is None:
            print("No draw has been performed yet.")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
        sys.exit(0)


if __name__ == "__main__":
    main()
