"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager, EmployeeImportError  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU = """
==========================================
  承庆道区1号 抽奖系统 / Lottery System
==========================================
1. 导入员工名单
2. 查看统计信息
3. 预览名单（按工龄排序前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
"""


class LotteryApp:
    """Interactive controller tying together all modules."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.prizes = []
        self.drawn = False

    def run(self) -> None:
        handlers = {
            "1": self._import_employees,
            "2": self._show_statistics,
            "3": self._preview,
            "4": self._query_employee,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._view_fairness,
            "8": self._save_report,
        }
        while True:
            print(MENU)
            choice = self._ask("请选择操作：").strip()
            if choice == "0":
                print("再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选择，请重新输入。")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\n操作已中断。")
            except EOFError:
                print("\n输入结束，程序退出。")
                break

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    def _import_employees(self) -> None:
        path = self._ask("请输入员工名单文件路径（CSV/TXT）：").strip().strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {len(employees)} 人。")
        print(self.employee_manager.format_statistics())

    def _show_statistics(self) -> None:
        if not self._require_employees():
            return
        print(self.employee_manager.format_statistics())

    def _preview(self) -> None:
        if not self._require_employees():
            return
        order = self._ask("排序方式（asc=工龄升序 / desc=工龄降序，默认 desc）：").strip().lower() or "desc"
        if order not in ("asc", "desc"):
            print("无效的排序方式。")
            return
        records = self.employee_manager.preview(order=order, limit=10)
        print(f"{'姓名':<12}{'工号':<12}{'积分':<8}{'工龄(月)':<10}")
        for record in records:
            print(f"{record['name']:<12}{record['employee_id']:<12}"
                  f"{record['score']:<8}{record['tenure']:<10}")

    def _query_employee(self) -> None:
        if not self._require_employees():
            return
        emp_id = self._ask("请输入工号：").strip()
        record = self.employee_manager.find_by_id(emp_id)
        if record is None:
            print("未找到该工号对应的员工。")
            return
        print(f"姓名：{record['name']}")
        print(f"工号：{record['employee_id']}")
        print(f"部门：{record['employee_id'][:2]}")
        print(f"参与积分：{record['score']}")
        print(f"工龄（月）：{record['tenure']}")

    def _run_draw(self) -> None:
        if not self._require_employees():
            return
        prizes = self.rule_configurator.run()
        if not prizes:
            return
        self.prizes = prizes
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        self.display.set_results(results)
        self.drawn = True
        print("抽奖完成。")

    def _view_results(self) -> None:
        if not self.drawn:
            print("尚未进行抽奖。")
            return
        self.display.display_results()

    def _view_fairness(self) -> None:
        if not self.drawn:
            print("尚未进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_report(self) -> None:
        if not self.drawn:
            print("尚未进行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果已保存至：{path}")

    def _require_employees(self) -> bool:
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return False
        return True


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
