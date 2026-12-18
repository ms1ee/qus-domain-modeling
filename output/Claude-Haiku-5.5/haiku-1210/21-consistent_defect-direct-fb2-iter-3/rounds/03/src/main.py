"""Entry point for the Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402


class LotterySystem:
    """Command-line controller for the lottery system."""

    MENU_ITEMS = (
        ("1", "导入员工名单"),
        ("2", "查看统计信息"),
        ("3", "预览员工名单（工龄排序前10条）"),
        ("4", "按工号查询员工"),
        ("5", "配置奖项并开始抽奖"),
        ("6", "查看抽奖结果"),
        ("7", "查看公平性报告"),
        ("8", "保存结果到TXT文件"),
        ("0", "退出系统"),
    )

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        handlers = {
            "1": self._import_employees,
            "2": self._show_summary,
            "3": self._preview,
            "4": self._query_employee,
            "5": self._run_draw,
            "6": self._view_results,
            "7": self._show_fairness,
            "8": self._save_results,
        }
        print("=== Cheng Qingdao District 1 Lottery System ===")
        while True:
            self._print_menu()
            choice = input("请选择操作: ").strip()
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新选择。")
                continue
            handler()
            print()

    def _print_menu(self):
        print("\n---------------- 主菜单 ----------------")
        for key, label in self.MENU_ITEMS:
            print(f"  {key}. {label}")
        print("----------------------------------------")

    # ------------------------------------------------------------ handlers
    def _import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT）: ").strip().strip('"')
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        self.results = None
        self.display.set_results({})
        print(f"导入成功，共 {count} 条记录。")
        for line in self.employee_manager.get_summary_lines():
            print(line)

    def _show_summary(self):
        for line in self.employee_manager.get_summary_lines():
            print(line)

    def _preview(self):
        if not self.employee_manager.employees:
            print("暂无员工数据，请先导入名单。")
            return
        choice = input("请选择排序方式 (1: 工龄升序, 2: 工龄降序): ").strip()
        descending = choice == "2"
        records = self.employee_manager.preview(descending=descending)
        order_text = "降序" if descending else "升序"
        print(f"工龄{order_text}前 {len(records)} 条记录：")
        self._print_employee_table(records)

    def _print_employee_table(self, records):
        print(f"  {'姓名':<12}{'工号':<12}{'部门':<6}{'参与积分':>8}{'工龄(月)':>10}")
        for emp in records:
            print(
                f"  {emp['name']:<12}{emp['employee_id']:<12}"
                f"{self.employee_manager.get_department(emp):<6}"
                f"{emp['score']:>8}{emp['tenure']:>10}"
            )

    def _query_employee(self):
        if not self.employee_manager.employees:
            print("暂无员工数据，请先导入名单。")
            return
        employee_id = input("请输入要查询的工号: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        print(f"姓名: {employee['name']}")
        print(f"工号: {employee['employee_id']}")
        print(f"部门: {self.employee_manager.get_department(employee)}")
        print(f"参与积分: {employee['score']}")
        print(f"工龄: {employee['tenure']} 个月")

    def _run_draw(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        configurator = RuleConfigurator()
        prizes = configurator.configure()
        if not prizes:
            print("已取消抽奖。")
            return
        try:
            results = self.engine.execute_lottery(self.employee_manager.employees, prizes)
        except ValueError as error:
            print(f"抽奖失败：{error}")
            return
        self.results = results
        self.display.set_results(results)
        print("抽奖完成！可通过菜单查看结果、公平性报告或保存文件。")

    def _view_results(self):
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.show_results(use_color=True)

    def _show_fairness(self):
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def _save_results(self):
        if self.results is None:
            print("暂无抽奖结果，请先进行抽奖。")
            return
        try:
            path = self.display.save_report(self.employee_manager.employees)
        except OSError as error:
            print(f"保存失败：{error}")
            return
        print(f"结果已保存至：{path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
