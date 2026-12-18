"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    # ------------------------------------------------------------------
    def run(self):
        print("==============================================")
        print("  承庆道区一抽奖系统 / Cheng Qingdao District 1 Lottery")
        print("==============================================")
        while True:
            self._print_menu()
            try:
                choice = input("请选择功能：").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n退出系统。")
                break

            if choice == "1":
                self._import_list()
            elif choice == "2":
                self.employee_manager.display_statistics()
            elif choice == "3":
                self._preview()
            elif choice == "4":
                self._query()
            elif choice == "5":
                self._run_draw()
            elif choice == "6":
                self._view_results()
            elif choice == "7":
                self._show_fairness()
            elif choice == "8":
                self._save_results()
            elif choice == "0":
                print("退出系统。")
                break
            else:
                print("无效选项，请重新输入。")

    @staticmethod
    def _print_menu():
        print("\n---------------- 主菜单 ----------------")
        print("1) 导入员工名单")
        print("2) 查看名单统计")
        print("3) 预览名单（按在职月数排序，前10条）")
        print("4) 按工号查询员工")
        print("5) 配置抽奖规则并开始抽奖")
        print("6) 查看抽奖结果")
        print("7) 查看公平性报告")
        print("8) 保存抽奖结果与报告")
        print("0) 退出")
        print("----------------------------------------")

    # ------------------------------------------------------------------
    def _import_list(self):
        path = input("请输入员工名单文件路径（CSV/文本）：").strip().strip('"')
        try:
            count = self.employee_manager.import_from_file(path)
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self.employee_manager.display_statistics()

    def _preview(self):
        if not self.employee_manager.employees:
            print("员工名单为空，请先导入名单。")
            return
        order = input("排序方式（1=升序，2=降序，默认升序）：").strip()
        self.employee_manager.display_preview(descending=(order == "2"))

    def _query(self):
        if not self.employee_manager.employees:
            print("员工名单为空，请先导入名单。")
            return
        employee_id = input("请输入要查询的工号：").strip()
        self.employee_manager.display_query(employee_id)

    def _run_draw(self):
        employees = self.employee_manager.employees
        if not employees:
            print("员工名单为空，请先导入名单。")
            return

        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            print("已取消抽奖。")
            return

        print("\n开始抽奖……")
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成。")
        self.display.display_results()

    def _view_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_results()

    def _show_fairness(self):
        if not self.has_results:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"结果与报告已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
