"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""
import os

from modules.employee_manager import EmployeeImportError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator
from utils.file_utils import FileUtils

MENU = """
==========================================
 Cheng Qingdao District 1 Lottery System
 城阳区一区抽奖系统
==========================================
1. 导入员工名单
2. 查看名单统计
3. 预览名单 / 按工号查询
4. 配置抽奖规则并抽奖
5. 查看中奖结果
6. 查看公平性报告
7. 保存抽奖结果与报告（TXT）
0. 退出
"""


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.rule = None
        self.draw_done = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        if os.name == "nt":
            os.system("")  # Enable ANSI escape sequences on Windows terminals.
        while True:
            print(MENU)
            try:
                choice = input("请输入操作编号: ").strip()
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_statistics()
                elif choice == "3":
                    self.preview_menu()
                elif choice == "4":
                    self.configure_and_draw()
                elif choice == "5":
                    self.show_results()
                elif choice == "6":
                    self.show_fairness()
                elif choice == "7":
                    self.save_outputs()
                elif choice == "0":
                    print("感谢使用，再见！")
                    break
                else:
                    print("无效的操作编号，请重新输入。")
            except (KeyboardInterrupt, EOFError):
                print("\n已退出程序。")
                break

    def _require_employees(self):
        if not self.employees:
            print("请先导入员工名单（菜单 1）。")
            return False
        return True

    def _ask_yes_no(self, prompt):
        while True:
            answer = input(prompt).strip().lower()
            if answer in ("y", "yes", "是"):
                return True
            if answer in ("n", "no", "否"):
                return False
            print("请输入 y 或 n。")

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）: ").strip()
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        self.rule = None
        self.draw_done = False
        print(f"导入成功，共 {len(employees)} 条员工记录。")
        self.employee_manager.print_summary()

    def show_statistics(self):
        if self._require_employees():
            self.employee_manager.print_summary()

    def preview_menu(self):
        if not self._require_employees():
            return
        print("1. 按入职月数升序预览前10条")
        print("2. 按入职月数降序预览前10条")
        print("3. 按工号精确查询")
        choice = input("请选择: ").strip()
        if choice == "1":
            self.employee_manager.print_preview(descending=False)
        elif choice == "2":
            self.employee_manager.print_preview(descending=True)
        elif choice == "3":
            employee_id = input("请输入员工工号: ").strip()
            self.employee_manager.query_by_id(employee_id)
        else:
            print("无效的选择。")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        rule = self.configurator.configure(self.employees)
        if rule is None or not rule.get("confirmed"):
            print("未确认规则，返回主菜单。")
            return
        self.rule = rule
        self.draw_done = False
        if self._ask_yes_no("规则已确认，是否立即开始抽奖？(y/n): "):
            self.run_draw()

    def run_draw(self):
        if self.rule is None:
            print("请先配置抽奖规则（菜单 4）。")
            return
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.employees, self.rule["prizes"])
        self.display.set_results(results)
        self.draw_done = True
        print("抽奖完成。\n")
        self.display.display_results()

    def show_results(self):
        if not self.draw_done:
            print("尚未进行抽奖，请先完成抽奖（菜单 4）。")
            return
        self.display.display_results()

    def show_fairness(self):
        if not self.draw_done:
            print("尚未进行抽奖，请先完成抽奖（菜单 4）。")
            return
        self.display.display_fairness_report(self.employees)

    def save_outputs(self):
        if not self.draw_done:
            print("尚未进行抽奖，请先完成抽奖（菜单 4）。")
            return
        path = self.display.save_report(self.employees)
        print(f"抽奖结果与公平性报告已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
