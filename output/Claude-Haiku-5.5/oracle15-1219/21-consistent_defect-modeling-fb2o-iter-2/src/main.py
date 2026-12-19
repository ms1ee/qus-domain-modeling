import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError, PREVIEW_SIZE
from modules.lottery_config import LotteryConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. Import employee list
2. View employee statistics
3. Preview employees (sorted by length of employment)
4. Query employee by ID
5. Configure lottery and draw
6. View draw results
7. View fairness report
8. Save results to TXT
0. Exit
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_list,
            "2": self.show_statistics,
            "3": self.preview,
            "4": self.query,
            "5": self.run_draw,
            "6": self.view_results,
            "7": self.view_fairness,
            "8": self.save_results,
        }
        try:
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
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    def import_list(self):
        path = input("Enter the path of the employee file (CSV/TXT): ").strip().strip('"')
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败: {error}")
            return
        except OSError as error:
            print(f"无法读取文件: {error}")
            return
        print(f"成功导入 {len(employees)} 条员工记录。")
        print(self.manager.format_summary())

    def show_statistics(self):
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        print(self.manager.format_summary())

    def preview(self):
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        order = input("Sort order: 1) ascending  2) descending [1]: ").strip()
        descending = order == "2"
        label = "descending" if descending else "ascending"
        print(f"Top {PREVIEW_SIZE} records by length of employment ({label}):")
        for index, employee in enumerate(
                self.manager.preview(descending=descending), start=1):
            print(EmployeeManager.format_employee_row(index, employee))

    def query(self):
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        employee_id = input("Enter employee ID: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"未找到员工编号: {employee_id}")
            return
        print(EmployeeManager.format_employee_row(1, employee))

    def run_draw(self):
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        configurator = LotteryConfigurator()
        prizes = configurator.run_configuration()
        if prizes is None:
            print("已取消抽奖。")
            return
        self.results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(self.results)
        print("\nDraw completed.")
        self.display.display_results()

    def view_results(self):
        if not self.results:
            print("暂无抽奖结果。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        self.display.set_results(self.results or {})
        self.display.display_fairness_report(self.manager.employees)

    def save_results(self):
        if not self.results:
            print("暂无抽奖结果可保存。")
            return
        if not self.manager.has_employees():
            print("请先导入员工名单。")
            return
        self.display.set_results(self.results)
        path = self.display.save_report(self.manager.employees)
        print(f"结果已保存至: {path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
