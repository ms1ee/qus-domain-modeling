"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_manager import EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator


def enable_ansi_colors():
    """Enable ANSI escape sequences on Windows consoles."""
    if os.name == "nt":
        os.system("")


class LotteryApp:
    """Interactive menu controller that wires all modules together."""

    MENU = (
        "\n==============================================\n"
        "  Cheng Qingdao District 1 Lottery System\n"
        "==============================================\n"
        "  1. 导入员工名单\n"
        "  2. 员工名单预览 / 查询\n"
        "  3. 配置抽奖规则并开始抽奖\n"
        "  4. 查看抽奖结果\n"
        "  5. 查看公平性报告\n"
        "  6. 保存结果与公平性报告(TXT)\n"
        "  0. 退出\n"
        "----------------------------------------------"
    )

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        while True:
            print(self.MENU)
            choice = input("请选择功能: ").strip()
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.preview_menu()
            elif choice == "3":
                self.run_lottery()
            elif choice == "4":
                self.display.display_results()
            elif choice == "5":
                self.display.display_fairness_report(self.manager.employees)
            elif choice == "6":
                self.save_report()
            elif choice == "0":
                print("感谢使用，再见。")
                break
            else:
                print("无效的选择，请重新输入。")

    def import_employees(self):
        path = input("请输入员工名单文件路径(CSV/TXT): ").strip().strip('"').strip("'")
        if not path:
            print("错误：文件路径不能为空。")
            return
        self.manager.import_file(path)

    def preview_menu(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        print("\n1. 按在职月数升序预览前10条")
        print("2. 按在职月数降序预览前10条")
        print("3. 按工号精确查询")
        choice = input("请选择: ").strip()
        if choice == "1":
            self.manager.preview(descending=False)
        elif choice == "2":
            self.manager.preview(descending=True)
        elif choice == "3":
            emp_id = input("请输入要查询的工号: ").strip()
            if not self.manager.query(emp_id):
                print(f"未找到工号为 {emp_id} 的员工。")
        else:
            print("无效的选择。")

    def run_lottery(self):
        if not self.manager.employees:
            print("请先导入员工名单，再进行抽奖。")
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            print("已取消抽奖。")
            return
        print("\n开始抽奖...\n")
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\n抽奖完成。")
        self.display.display_results()

    def save_report(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"报告已保存至: {path}")


def main():
    enable_ansi_colors()
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
