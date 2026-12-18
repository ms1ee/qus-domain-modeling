"""Entry point: Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import EmployeeImportError  # noqa: E402

MENU = """
========== Cheng Qingdao District 1 Lottery System ==========
1. 导入员工名单 (Import employee list)
2. 查看统计摘要 (Summary statistics)
3. 预览员工 - 按工作年限升序/降序前10条 (Preview top 10)
4. 按工号查询员工 (Query by employee ID)
5. 配置抽奖规则并开始抽奖 (Configure rules and draw)
6. 查看抽奖结果 (View draw results)
7. 查看公平性报告 (View fairness report)
8. 保存结果为TXT文件 (Save results to TXT)
0. 退出 (Exit)
"""


class LotteryApp:
    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        handlers = {
            "1": self._import_list,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_results,
        }
        while True:
            print(MENU)
            choice = input("请选择 (Select): ").strip()
            if choice == "0":
                print("再见! (Goodbye)")
                return
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            handler()

    def _import_list(self):
        path = input("请输入员工名单文件路径(CSV/TXT): ").strip().strip('"')
        try:
            count = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败: {exc}")
            return
        print(f"导入成功，共 {count} 条记录。")
        self.manager.print_summary()

    def _show_summary(self):
        self.manager.print_summary()

    def _preview(self):
        if not self._require_employees():
            return
        choice = input("排序方式: 1. 升序(ascending)  2. 降序(descending) [默认2]: ").strip()
        order = "asc" if choice == "1" else "desc"
        self.manager.print_preview(order)

    def _query(self):
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        emp = self.manager.query_by_id(employee_id)
        if emp is None:
            print("未找到该工号的员工。")
            return
        print(
            f"Name: {emp['name']} | ID: {emp['employee_id']} | "
            f"Dept: {self.manager.department_of(emp['employee_id'])} | "
            f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
        )

    def _run_draw(self):
        if not self._require_employees():
            return
        prizes = self.rules.interactive_configure(len(self.manager.employees))
        if not prizes:
            return
        results = self.engine.execute_lottery(self.manager.employees, prizes)
        self.display.set_results(results)
        print("\n抽奖完成！(Draw completed)")
        self.display.display_results()

    def _view_results(self):
        self.display.display_results()

    def _view_fairness(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def _save_results(self):
        if not self.display.has_results():
            print("暂无抽奖结果，请先进行抽奖。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果已保存至: {path}")

    def _require_employees(self):
        if not self.manager.employees:
            print("请先导入员工名单。")
            return False
        return True


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
