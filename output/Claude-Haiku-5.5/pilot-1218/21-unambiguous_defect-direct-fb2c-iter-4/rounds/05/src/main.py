"""Entry point: Cheng Qingdao District 1 Lottery System (command-line interface)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import (  # noqa: E402
    EmployeeListError,
    EmployeeManager,
    get_department,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.formatting import ask_text, format_table  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. Show employee statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run draw
6. View draw results
7. View fairness report
8. Save draw results and fairness report (TXT)
0. Exit
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    @property
    def employees(self):
        return self.manager.employees

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query_by_id,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = ask_text("Select an option: ")
            if choice == "0":
                print("Goodbye.")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("Invalid option. Please try again.")
                continue
            handler()

    def _require_employees(self):
        if not self.employees:
            print("No employee list loaded. Please import one first (option 1).")
            return False
        return True

    def _require_results(self):
        if not self.has_results:
            print("No draw results yet. Please run a draw first (option 5).")
            return False
        return True

    def import_list(self):
        path = ask_text("Enter the path of the employee list file (CSV/TXT): ")
        if not path:
            print("No file path given.")
            return
        try:
            self.manager.import_file(path)
        except EmployeeListError as exc:
            print(f"导入失败：{exc}")
            print("导入已终止，名单未更新。")
            return
        print("Import successful.")
        self.manager.print_summary(self.employees)

    def show_statistics(self):
        if not self._require_employees():
            return
        self.manager.print_summary(self.employees)

    def preview(self):
        if not self._require_employees():
            return
        order = ask_text("Sort by length of employment: 1) ascending  2) descending [2]: ")
        descending = order != "1"
        records = self.manager.preview(self.employees, descending)
        rows = [
            [i, r["name"], r["employee_id"], get_department(r["employee_id"]),
             r["score"], r["tenure"]]
            for i, r in enumerate(records, start=1)
        ]
        order_text = "descending" if descending else "ascending"
        print(f"Top {len(records)} records sorted by length of employment ({order_text}):")
        print(format_table(
            ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"], rows))

    def query_by_id(self):
        if not self._require_employees():
            return
        employee_id = ask_text("Enter employee ID: ")
        emp = self.manager.find_by_id(self.employees, employee_id)
        if emp is None:
            print(f"No employee found with ID '{employee_id}'.")
            return
        print("Employee record:")
        print(f"  Name: {emp['name']}")
        print(f"  Employee ID: {emp['employee_id']}")
        print(f"  Department: {get_department(emp['employee_id'])}")
        print(f"  Participation points: {emp['score']}")
        print(f"  Length of employment (months): {emp['tenure']}")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        prizes = self.configurator.configure(len(self.employees))
        if prizes is None:
            return
        print("\nStarting the draw...")
        try:
            results = self.engine.execute_lottery(self.employees, prizes)
        except ValueError as exc:
            print(f"Draw failed: {exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("Draw completed.\n")
        self.display.display_results()

    def view_results(self):
        if not self._require_results():
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self._require_results():
            return
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_results():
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
