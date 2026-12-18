"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeListManager, EmployeeImportError  # noqa: E402
from modules.lottery_config import LotteryConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.employee_list import department_of  # noqa: E402


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show summary statistics
3. Preview top 10 by length of employment
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. Show fairness report
8. Save results to TXT file
0. Exit
"""


def format_employee_row(employee):
    return (
        f"{employee['name']} | ID: {employee['employee_id']} | "
        f"Dept: {department_of(employee['employee_id'])} | "
        f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
    )


class LotterySystem:
    def __init__(self):
        self.manager = EmployeeListManager()
        self.configurator = LotteryConfigurator()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_by_id,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.show_fairness,
            "8": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    def _require_employees(self):
        if self.manager.total_count == 0:
            print("Please import the employee list first (option 1).")
            return False
        return True

    def import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ")
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        print(f"成功导入 {count} 名员工。 Imported {count} employees from {self.manager.source_file}.")
        self.show_summary()

    def show_summary(self):
        if not self._require_employees():
            return
        stats = self.manager.summary_statistics()
        print("\n=== Summary Statistics ===")
        print(f"Total number of people: {stats.total_count}")
        print("Department headcount ratios:")
        for dept, ratio in stats.department_headcount_ratios.items():
            print(f"  {dept}: {ratio * 100:.2f}%")
        print("Participation points distribution:")
        print(f"  Maximum: {stats.max_points}")
        print(f"  Minimum: {stats.min_points}")
        print(f"  Average: {stats.average_points:.2f}")

    def preview(self):
        if not self._require_employees():
            return
        choice = input("Sort by length of employment: 1) ascending  2) descending [2]: ").strip()
        ascending = choice == "1"
        records = self.manager.preview(ascending=ascending)
        print(f"\n=== Top {len(records)} by length of employment ({'ascending' if ascending else 'descending'}) ===")
        for index, employee in enumerate(records, start=1):
            print(f"{index:>3}. {format_employee_row(employee)}")

    def query_by_id(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ")
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print("No employee found with that ID.")
        else:
            print(format_employee_row(employee))

    def run_draw(self):
        if not self._require_employees():
            return
        confirmed = self.configurator.configure(self.manager.total_count)
        if not confirmed:
            print("Draw cancelled.")
            return
        engine = LotteryEngine()
        results = engine.execute_lottery(self.manager.employees, self.configurator.prizes)
        self.display.set_results(results)
        self.has_draw = True
        print("Draw completed. Use option 6 to view results, option 7 for the fairness report.")

    def view_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.has_draw:
            print("No draw has been executed yet.")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
