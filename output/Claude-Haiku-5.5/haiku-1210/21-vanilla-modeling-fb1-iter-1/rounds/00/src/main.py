"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import LotteryRuleConfigurator  # noqa: E402


MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. 导入员工名单
 2. 查看名单统计
 3. 预览工龄排序（前10条）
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
        self.manager = EmployeeManager()
        self.configurator = LotteryRuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    @property
    def employees(self):
        return self.manager.employees

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        try:
            while True:
                print(MENU)
                choice = input("请选择操作: ").strip()
                if choice == "0":
                    print("已退出抽奖系统。")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效的选择，请重新输入。")
                    continue
                try:
                    handler()
                except (OSError, ValueError) as exc:
                    print(f"操作失败：{exc}")
        except (KeyboardInterrupt, EOFError):
            print("\n已退出抽奖系统。")

    def _import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）: ").strip().strip('"').strip("'")
        if not path:
            print("文件路径不能为空。")
            return
        try:
            employees = self.manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，已终止导入：{exc}")
            return
        except OSError as exc:
            print(f"导入失败，已终止导入：{exc}")
            return
        print(f"导入成功，共 {len(employees)} 条员工记录。")
        self.manager.print_summary()

    def _show_summary(self):
        if not self._ensure_employees():
            return
        self.manager.print_summary()

    def _preview(self):
        if not self._ensure_employees():
            return
        order = input("排序方式 (desc=降序 / asc=升序，默认降序): ").strip().lower()
        self.manager.print_preview("asc" if order == "asc" else "desc")

    def _query(self):
        if not self._ensure_employees():
            return
        employee_id = input("请输入员工工号: ").strip()
        if not employee_id:
            print("工号不能为空。")
            return
        self.manager.print_query_result(employee_id)

    def _run_draw(self):
        if not self._ensure_employees():
            return
        prizes = self.configurator.configure(len(self.employees))
        if prizes is None:
            return
        self.results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(self.results)
        print("抽奖已完成，可通过菜单查看结果、公平性报告或保存文件。")

    def _view_results(self):
        if self.results is None:
            print("尚未进行抽奖，请先执行操作 5。")
            return
        self.display.display_results()

    def _view_fairness(self):
        if self.results is None:
            print("尚未进行抽奖，请先执行操作 5。")
            return
        self.display.display_fairness_report(self.employees)

    def _save_results(self):
        if self.results is None:
            print("尚未进行抽奖，请先执行操作 5。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果已保存至：{path}")

    def _ensure_employees(self):
        if not self.employees:
            print("当前没有员工数据，请先执行操作 1 导入员工名单。")
            return False
        return True


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
