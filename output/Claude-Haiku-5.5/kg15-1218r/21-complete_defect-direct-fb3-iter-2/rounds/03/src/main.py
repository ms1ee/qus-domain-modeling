"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import EmployeeImportError  # noqa: E402


MENU = """
===== Cheng Qingdao District 1 Lottery System =====
1. Import employee list
2. View summary statistics
3. Preview records (top 10 by length of employment)
4. Query employee by ID
5. Configure rules and run lottery
6. View draw results
7. View fairness report
8. Save results and report to TXT
0. Exit
"""


class LotteryApp:
    """Application controller wiring the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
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
                print("Invalid option. Please try again.")
                continue
            try:
                handler()
            except EmployeeImportError as exc:
                print(f"错误：{exc}")
            except ValueError as exc:
                print(f"错误：{exc}")

    def import_list(self):
        path = input("Enter the employee list file path (CSV/TXT): ").strip()
        count = self.manager.import_file(path)
        print(f"Import successful: {count} record(s) loaded.")
        self.manager.print_summary()

    def show_summary(self):
        self.manager.print_summary()

    def preview(self):
        if not self.manager.has_data():
            print("尚未导入员工名单。")
            return
        choice = input("Sort order - 1: descending, 2: ascending (default 1): ").strip()
        descending = choice != "2"
        self.manager.print_preview(descending)

    def query(self):
        if not self.manager.has_data():
            print("尚未导入员工名单。")
            return
        employee_id = input("Enter employee ID: ").strip()
        emp = self.manager.query_by_id(employee_id)
        if emp is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        print("\n----- Employee Record -----")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {self.manager.department_of(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment (months): {emp['tenure']}")
        print("---------------------------")

    def run_draw(self):
        if not self.manager.has_data():
            print("请先导入员工名单。")
            return
        prizes = self.configurator.configure()
        if prizes is None:
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\nLottery completed.")
        self.display.display_results()
        self.display.display_fairness_report(self.manager.employees)

    def view_results(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.display.has_results():
            print("暂无抽奖结果，报告将仅包含空结果。")
        path = self.display.save_report(self.manager.employees)
        print(f"Report saved to: {path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")


if __name__ == "__main__":
    main()
