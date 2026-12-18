"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line tool)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeImportError, EmployeeList  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_configurator import RuleConfigurator  # noqa: E402


MENU_TEXT = """
==== Cheng Qingdao District 1 Lottery System ====
1. Import employee list
2. Show employee list summary
3. Preview employee list (top 10 by length of employment)
4. Query employee by ID
5. Configure lottery rules and draw
6. View draw results and fairness report
7. Save results and fairness report to TXT file
0. Exit
"""

ROW_HEADER = f"{'No.':<6}{'Name':<16}{'Employee ID':<16}{'Department':<12}{'Points':<10}{'Tenure(m)':<10}"


def format_employee_row(index, employee):
    from utils.stats import department_code

    return (
        f"{index:<6}{employee['name']:<16}{employee['employee_id']:<16}"
        f"{department_code(employee['employee_id']):<12}"
        f"{employee['score']:<10}{employee['tenure']:<10}"
    )


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------ main loop
    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._configure_and_draw,
            "6": self._view_results,
            "7": self._save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = input("Select an option: ").strip()
            if choice == "0":
                print("Goodbye.")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option, please try again.")
                continue
            handler()

    # ------------------------------------------------------------------ employee list
    def _import_employees(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"').strip("'")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self._show_summary()

    def _require_employees(self):
        if not self.employee_list.employees:
            print("No employee list loaded. Please import an employee list first.")
            return False
        return True

    def _show_summary(self):
        if not self._require_employees():
            return
        summary = self.employee_list.summary()
        print("\n--- Employee List Summary ---")
        print(f"Source file: {self.employee_list.source_file_name}")
        print(f"Imported at: {self.employee_list.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for code, headcount, ratio in summary["departments"]:
            print(f"  {code}: {headcount} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['max_points']}")
        print(f"  Minimum: {summary['min_points']}")
        print(f"  Average: {summary['avg_points']:.2f}")

    def _preview(self):
        if not self._require_employees():
            return
        order = input("Sort by length of employment: a = ascending, d = descending [d]: ").strip().lower()
        descending = order != "a"
        rows = self.employee_list.preview(descending=descending, limit=10)
        print(f"\nTop {len(rows)} records sorted by length of employment ({'descending' if descending else 'ascending'}):")
        print(ROW_HEADER)
        for index, employee in enumerate(rows, start=1):
            print(format_employee_row(index, employee))

    def _query(self):
        if not self._require_employees():
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.employee_list.query_by_id(employee_id)
        if employee is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print(ROW_HEADER)
        print(format_employee_row(1, employee))

    # ------------------------------------------------------------------ draw
    def _configure_and_draw(self):
        if not self._require_employees():
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            print("Draw cancelled. Returning to the main menu.")
            return
        results = self.engine.execute_lottery(self.employee_list.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\nDraw completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.employee_list.employees)

    def _view_results(self):
        if not self.has_results:
            print("No draw results yet. Please run a draw first.")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.employee_list.employees)

    def _save_results(self):
        if not self.has_results:
            print("No draw results yet. Please run a draw first.")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"Results saved to: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExited.")


if __name__ == "__main__":
    main()
