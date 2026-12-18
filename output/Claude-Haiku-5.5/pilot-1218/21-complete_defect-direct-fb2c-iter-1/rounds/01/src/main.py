"""Entry point of the Cheng Qingdao District 1 Lottery System (command-line)."""

import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeFormatError, EmployeeManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfig
from utils.file_utils import FileUtils


MENU = """
==============================================
  Cheng Qingdao District 1 Lottery System
==============================================
1. 导入员工名单
2. 查看名单统计
3. 预览名单（按工龄排序，前10条）
4. 按工号查询员工
5. 配置抽奖规则并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果与报告（TXT）
0. 退出
"""


class LotterySystemApp:
    """Command-line controller wiring all modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.file_utils = FileUtils()
        self.results = None

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.show_preview,
            "4": self.query_employee,
            "5": self.run_lottery,
            "6": self.show_results,
            "7": self.show_fairness,
            "8": self.save_outputs,
        }
        while True:
            print(MENU)
            choice = input("请选择功能: ").strip()
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选择，请重新输入。")
                continue
            try:
                handler()
            except KeyboardInterrupt:
                print("\n操作已取消。")
            except Exception as error:  # keep the menu alive on unexpected errors
                print(f"发生错误：{error}")

    def _require_employees(self):
        if not self.manager.employees:
            print("尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/TXT，字段：姓名,工号,参与积分,工龄月数）: ").strip()
        if not path:
            print("文件路径不能为空。")
            return
        try:
            employees = self.manager.import_file(path)
        except EmployeeFormatError as error:
            print(f"错误：{error}")
            return
        print(f"导入成功，共 {len(employees)} 人。")
        self.manager.print_summary()

    def show_summary(self):
        if self._require_employees():
            self.manager.print_summary()

    def show_preview(self):
        if not self._require_employees():
            return
        order = input("排序方式 (asc=升序 / desc=降序，默认 asc): ").strip().lower() or "asc"
        if order not in ("asc", "desc"):
            print("无效的排序方式，使用默认升序。")
            order = "asc"
        self.manager.print_preview(order)

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = input("请输入工号: ").strip()
        self.manager.print_query(employee_id)

    def run_lottery(self):
        if not self._require_employees():
            return
        rules = RuleConfig()
        confirmed = rules.configure_interactive()
        if not confirmed:
            print("已取消抽奖。")
            return
        print("\n开始抽奖...")
        self.results = self.engine.execute_lottery(self.manager.employees, rules.get_prizes())
        self.display.set_results(self.results)
        if self.engine.warnings:
            print("\n提示：部分奖项未能完成抽取：")
            for warning in self.engine.warnings:
                print(f"  - {warning}")
        print("\n抽奖完成。")
        self.display.display_results()

    def show_results(self):
        if self.results is None:
            print("尚无抽奖结果，请先进行抽奖。")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("尚无抽奖结果，请先进行抽奖。")
            return
        self.display.display_fairness_report(self.manager.employees)

    def save_outputs(self):
        if self.results is None:
            print("尚无抽奖结果，请先进行抽奖。")
            return
        path = self.display.save_report(self.manager.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main():
    LotterySystemApp().run()


if __name__ == "__main__":
    main()
