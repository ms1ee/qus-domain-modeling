"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.lottery_rules import RuleConfigurator
from modules.result_display import ResultDisplay


MENU = """
==============================
 诚庆道区一号 抽奖系统
==============================
 1. 导入员工名单
 2. 名单预览 / 查询
 3. 配置奖项并开始抽奖
 4. 查看中奖结果
 5. 查看公平性报告
 6. 保存抽奖结果与报告(TXT)
 0. 退出
==============================
"""


def enable_ansi_colors():
    """Enable ANSI escape handling on Windows terminals."""
    if os.name == "nt":
        os.system("")


class LotterySystem:
    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        while True:
            print(MENU)
            choice = input("请选择功能: ").strip()
            if choice == "1":
                self.import_list()
            elif choice == "2":
                self.preview_menu()
            elif choice == "3":
                self.run_lottery()
            elif choice == "4":
                self.show_results()
            elif choice == "5":
                self.show_fairness()
            elif choice == "6":
                self.save_outputs()
            elif choice == "0":
                print("感谢使用，再见！")
                return
            else:
                print("无效选择，请重新输入。")

    # ------------------------------------------------------------------
    def import_list(self):
        path = input("请输入名单文件路径（CSV/TXT）: ").strip().strip('"')
        try:
            self.employee_manager.import_file(path)
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"导入失败：{exc}")
            return
        print("导入成功。")
        self.employee_manager.print_statistics()

    def preview_menu(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单。")
            return
        print("1. 按工龄升序预览前10名")
        print("2. 按工龄降序预览前10名")
        print("3. 按工号查询员工")
        choice = input("请选择: ").strip()
        if choice in ("1", "2"):
            records = self.employee_manager.preview(descending=(choice == "2"))
            self.employee_manager.print_table(records)
        elif choice == "3":
            employee_id = input("请输入工号: ").strip()
            emp = self.employee_manager.query_by_id(employee_id)
            if emp is None:
                print("未找到该工号的员工。")
            else:
                self.employee_manager.print_table([emp])
        else:
            print("无效选择。")

    def run_lottery(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单。")
            return
        prizes = self.configurator.configure(len(self.employee_manager.employees))
        if not prizes:
            return
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成，可通过菜单查看结果。")

    def show_results(self):
        if not self.has_results:
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.has_results:
            print("尚未进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if not self.has_results:
            print("尚未进行抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"报告已保存至：{path}")


def main():
    enable_ansi_colors()
    system = LotterySystem()
    try:
        system.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
