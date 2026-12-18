"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


MENU_TEXT = """
========================================
 程庆道一区抽奖系统
========================================
1. 导入员工名单
2. 查看名单统计
3. 预览名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果与公平性报告
7. 保存抽奖结果为TXT文件
0. 退出
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.results = None

    def run(self) -> None:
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
            print(MENU_TEXT)
            try:
                choice = input("请输入选项: ").strip()
                if choice == "0":
                    print("感谢使用，再见！")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效选项，请重新输入。")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break

    def _require_employees(self) -> bool:
        if not self.employees:
            print("请先导入员工名单。")
            return False
        return True

    def import_employees(self) -> None:
        path = input("请输入名单文件路径（CSV/TXT）: ").strip().strip('"')
        try:
            employees = self.manager.load_from_file(path)
        except (OSError, ValueError) as exc:
            print(f"导入失败：{exc}")
            return
        self.employees = employees
        self.results = None
        print("导入成功。")
        print(self.manager.summary(self.employees))

    def show_statistics(self) -> None:
        if not self._require_employees():
            return
        print(self.manager.summary(self.employees))

    def preview_employees(self) -> None:
        if not self._require_employees():
            return
        choice = input("排序方式 1-工龄升序  2-工龄降序（默认升序）: ").strip()
        rows = self.manager.preview(self.employees, descending=(choice == "2"))
        print("\n=== 名单预览（前10条，按工龄排序）===")
        for index, employee in enumerate(rows, start=1):
            print(f"{index:>2}. {self.manager.format_row(employee)}")

    def query_employee(self) -> None:
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        employee = self.manager.query_by_id(self.employees, employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
        else:
            print(self.manager.format_row(employee))

    def run_lottery(self) -> None:
        if not self._require_employees():
            return
        prizes = self.configurator.configure()
        if not prizes:
            print("已取消抽奖。")
            return
        results = self.engine.execute_lottery(self.employees, prizes)
        self.results = results
        self.display.set_results(results)
        print("\n抽奖完成！")
        self.display.display_results()

    def view_results(self) -> None:
        if not self._require_employees():
            return
        if not self.results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.employees)

    def save_results(self) -> None:
        if not self._require_employees():
            return
        if not self.results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果已保存至：{path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
