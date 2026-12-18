"""Entry point for the Cheng Qingdao District 1 Lottery System (CLI)."""

import os
import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils


MENU_TEXT = """
==== 承青岛区1 抽奖系统 ====
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.manager = EmployeeManager(self.file_utils)
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.has_results = False
        self._handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.start_lottery,
            "6": self.show_results,
            "7": self.show_fairness_report,
            "8": self.save_results,
        }

    def run(self):
        print("欢迎使用 承青岛区1 抽奖系统")
        while True:
            print(MENU_TEXT)
            choice = input("请输入选项：").strip()
            if choice == "0":
                print("感谢使用，再见。")
                break
            handler = self._handlers.get(choice)
            if handler is None:
                print("无效选项，请重新输入。")
            else:
                handler()

    def import_employees(self):
        path = input("请输入名单文件路径（CSV/TXT）：").strip().strip('"')
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，已终止导入：{exc}")
            return
        self.has_results = False
        print(f"导入成功，共 {len(employees)} 人。")
        print(self.manager.build_summary())

    def show_statistics(self):
        if not self.manager.employees:
            print("请先导入名单。")
            return
        print(self.manager.build_summary())

    def preview_employees(self):
        if not self.manager.employees:
            print("请先导入名单。")
            return
        order = input("排序方式：1-工龄升序  2-工龄降序（默认1）：").strip()
        descending = order == "2"
        label = "降序" if descending else "升序"
        rows = self.manager.preview(descending=descending)
        print(f"\n--- 按工龄{label}预览（前 {len(rows)} 条）---")
        for index, employee in enumerate(rows, start=1):
            print(self._format_employee(index, employee))

    def query_employee(self):
        if not self.manager.employees:
            print("请先导入名单。")
            return
        employee_id = input("请输入工号：").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
        else:
            print(self._format_employee(None, employee))

    def start_lottery(self):
        if not self.manager.employees:
            print("请先导入名单。")
            return
        prizes = RuleConfigurator().configure()
        if not prizes:
            print("已取消抽奖。")
            return

        employees = self.manager.get_engine_employees()
        print("\n开始抽奖...")
        try:
            results = self.engine.execute_lottery(employees, prizes)
        except ValueError as exc:
            print(f"抽奖配置错误：{exc}")
            return

        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成。")
        self.display.display_results()
        print()
        self.display.display_fairness_report(employees)

    def show_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.manager.get_engine_employees())

    def save_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.manager.get_engine_employees())
        print(f"结果与公平性报告已保存至：{path}")

    @staticmethod
    def _format_employee(index, employee):
        prefix = f"{index}. " if index is not None else ""
        return (
            f"{prefix}姓名：{employee['name']} | 工号：{employee['employee_id']} | "
            f"部门：{EmployeeManager.get_department(employee['employee_id'])} | "
            f"积分：{employee['score']} | 工龄：{employee['tenure']} 个月"
        )


def main():
    if os.name == "nt":
        os.system("")  # enable ANSI escape sequences in Windows terminals
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
        sys.exit(0)


if __name__ == "__main__":
    main()
