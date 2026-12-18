"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import (  # noqa: E402
    EmployeeImportError,
    EmployeeManager,
    find_employee_by_id,
    format_employee_row,
    format_statistics,
    preview_employees,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import configure_prizes  # noqa: E402
from utils.console import ask, enable_terminal_colors  # noqa: E402

MENU_TEXT = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
1. 导入员工名单
2. 查看名单统计
3. 预览 / 查询员工
4. 配置抽奖规则并开始抽奖
5. 查看抽奖结果
6. 查看公平性报告
7. 保存抽奖结果
0. 退出
"""


class LotteryApp:
    """Interactive command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        enable_terminal_colors()
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能: ")
            if choice == "1":
                self._import_list()
            elif choice == "2":
                self._show_statistics()
            elif choice == "3":
                self._preview_menu()
            elif choice == "4":
                self._run_lottery()
            elif choice == "5":
                self._view_results()
            elif choice == "6":
                self._view_fairness()
            elif choice == "7":
                self._save_results()
            elif choice == "0":
                print("感谢使用，再见！")
                break
            else:
                print("无效选项，请重新输入。")

    def _require_employees(self):
        if not self.manager.is_loaded():
            print("请先导入员工名单。")
            return False
        return True

    def _import_list(self):
        path = ask("请输入员工名单文件路径（CSV/TXT）: ").strip('"')
        try:
            employees = self.manager.load_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        self.display.set_results({})
        print("导入成功。")
        for line in format_statistics(employees):
            print(line)

    def _show_statistics(self):
        if not self._require_employees():
            return
        for line in format_statistics(self.manager.employees):
            print(line)

    def _preview_menu(self):
        if not self._require_employees():
            return
        print("\n1. 预览前10条（工龄升序）")
        print("2. 预览前10条（工龄降序）")
        print("3. 按员工编号查询")
        choice = ask("请选择: ")
        if choice in ("1", "2"):
            descending = choice == "2"
            rows = preview_employees(self.manager.employees, descending=descending)
            print("\n=== 预览（按工龄{}）===".format("降序" if descending else "升序"))
            for index, employee in enumerate(rows, start=1):
                print(format_employee_row(index, employee))
        elif choice == "3":
            emp_id = ask("请输入员工编号: ")
            employee = find_employee_by_id(self.manager.employees, emp_id)
            if employee is None:
                print("未找到该员工编号对应的员工。")
            else:
                print(format_employee_row(1, employee))
        else:
            print("无效选项。")

    def _run_lottery(self):
        if not self._require_employees():
            return
        prizes = configure_prizes(len(self.manager.employees))
        if not prizes:
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\n抽奖完成。")
        self.display.display_results()

    def _view_results(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def _view_fairness(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self):
        if not self._require_employees():
            return
        if not self.display.has_results():
            print("暂无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"抽奖结果已保存至：{path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
