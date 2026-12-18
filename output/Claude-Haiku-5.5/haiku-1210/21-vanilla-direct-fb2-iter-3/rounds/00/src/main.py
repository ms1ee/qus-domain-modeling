"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from utils.file_utils import FileUtils  # noqa: E402

MENU = """
==========================================
   Cheng Qingdao District 1 Lottery System
==========================================
1. 导入员工名单
2. 查看员工统计信息
3. 预览员工记录（工龄前10）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 保存抽奖结果与公平性报告（TXT）
0. 退出
"""


class LotteryApp:
    """Coordinates the interactive menu and the lottery modules."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.configurator = RuleConfigurator()
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.view_results,
            "7": self.save_results,
        }
        while True:
            print(MENU)
            try:
                choice = input("请选择功能：").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新输入。")
                continue
            try:
                handler()
            except EmployeeImportError as exc:
                print(exc)
            except (ValueError, KeyError) as exc:
                print("操作失败：{}".format(exc))
            except (EOFError, KeyboardInterrupt):
                print()
                break

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）：").strip().strip('"').strip("'")
        self.manager.import_file(path)
        print("导入成功，共 {} 条记录。".format(len(self.manager.employees)))
        print(self.manager.format_statistics())

    def show_statistics(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        print(self.manager.format_statistics())

    def preview_employees(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        order = input("排序方式 1-工龄升序 2-工龄降序（默认 2）：").strip()
        ascending = order == "1"
        preview = self.manager.preview_by_tenure(ascending=ascending)
        print("工龄{}排序的前 {} 条记录：".format(
            "升序" if ascending else "降序", len(preview)))
        print(EmployeeManager.format_employee_table(preview))

    def query_employee(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        emp_id = input("请输入工号：").strip()
        emp = self.manager.query_by_id(emp_id)
        if emp is None:
            print("未找到工号为 {} 的员工。".format(emp_id))
            return
        print(EmployeeManager.format_employee_table([emp]))

    def run_lottery(self):
        employees = self.manager.employees
        if not employees:
            print("请先导入员工名单。")
            return
        prizes = self.configurator.configure(len(employees))
        if prizes is None:
            return
        self.results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.results)
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def view_results(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self.display.set_results(self.results)
        self.display.display_results()

    def save_results(self):
        if not self.results:
            print("暂无抽奖结果，请先完成抽奖。")
            return
        self.display.set_results(self.results)
        path = self.display.save_report(self.manager.employees)
        print("结果已保存至：{}".format(path))


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
