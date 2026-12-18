"""Entry point of the Cheng Qingdao District 1 Lottery System (command line)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeImportError, EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfigurator  # noqa: E402

MENU = """
========================================
 Cheng Qingdao District 1 Lottery System
========================================
 1. 导入员工名单
 2. 查看统计摘要
 3. 预览记录（按工龄排序前10条）
 4. 按工号查询员工
 5. 配置奖项并开始抽奖
 6. 查看抽奖结果
 7. 查看公平性报告
 8. 保存抽奖结果与报告（TXT）
 0. 退出
"""


class LotteryApp:
    """Command-line application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_records,
            "4": self.query_employee,
            "5": self.configure_and_draw,
            "6": self.view_results,
            "7": self.view_fairness_report,
            "8": self.save_results,
        }
        while True:
            print(MENU)
            choice = input("请选择操作: ").strip()
            if choice == "0":
                print("已退出抽奖系统。")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选择，请重新输入。")
                continue
            handler()

    def _require_employees(self):
        if not self.employees:
            print("尚未导入员工名单，请先执行选项 1。")
            return False
        return True

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT，字段：姓名,工号,参与积分,工龄月数）: ").strip()
        if not path:
            print("文件路径不能为空。")
            return
        try:
            self.employee_manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        self.has_draw = False
        print("导入成功。")
        print(self.employee_manager.build_summary())

    def show_summary(self):
        if not self._require_employees():
            return
        print(self.employee_manager.build_summary())

    def preview_records(self):
        if not self._require_employees():
            return
        order = input("排序方式：1. 工龄降序  2. 工龄升序（默认 1）: ").strip()
        descending = order != "2"
        print("\n=== 工龄{}前10条记录 ===".format("降序" if descending else "升序"))
        records = self.employee_manager.preview_by_tenure(descending=descending)
        print(self.employee_manager.format_records(records))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print("未找到工号为 {} 的员工。".format(employee_id))
            return
        print(self.employee_manager.format_records([employee]))

    def configure_and_draw(self):
        if not self._require_employees():
            return
        headcount = len(self.employees)
        prizes = self.rule_configurator.configure_prizes(headcount)
        prizes = self.rule_configurator.adjust_order(prizes)
        if not self.rule_configurator.confirm(prizes, headcount):
            print("已取消抽奖，返回主菜单。")
            return
        print("\n开始抽奖...")
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_draw = True
        self.display.display_results()
        print()
        self.display.display_fairness_report(self.employees)

    def view_results(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先执行选项 5。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("尚无抽奖结果，仅能显示空的公平性报告。")
        self.display.display_fairness_report(self.employees)

    def save_results(self):
        if not self._require_employees():
            return
        if not self.has_draw:
            print("尚无抽奖结果，将仅保存公平性报告。")
        path = self.display.save_report(self.employees)
        print("报告已保存至：{}".format(path))


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已中断，退出。")


if __name__ == "__main__":
    main()
