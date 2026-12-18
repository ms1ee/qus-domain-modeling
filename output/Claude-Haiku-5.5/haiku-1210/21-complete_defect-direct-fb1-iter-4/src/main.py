"""Entry point for the Cheng Qingdao District 1 Lottery System (command line)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig, WEIGHT_RULE_LABELS  # noqa: E402
from utils.formatting import format_table  # noqa: E402

MENU = """
========== 成华区一区抽奖系统 ==========
1. 导入员工名单
2. 查看员工统计信息
3. 预览员工（按工龄排序，前10条）
4. 按员工编号查询
5. 配置抽奖规则
6. 执行抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存结果报告(TXT)
0. 退出
========================================"""


def _prompt(text):
    return input(text).strip()


class LotteryApp:
    """Command-line application coordinating all modules."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    @property
    def employees(self):
        return self.employee_manager.employees

    def run(self):
        print("欢迎使用成华区一区抽奖系统。")
        handlers = {
            "1": self.import_employees,
            "2": self.show_statistics,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.execute_draw,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_report,
        }
        while True:
            print(MENU)
            choice = _prompt("请选择操作: ")
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            try:
                handler()
            except ValueError as error:
                print(f"错误：{error}")
            except OSError as error:
                print(f"文件操作失败：{error}")

    # ------------------------------------------------------------ handlers
    def import_employees(self):
        path = _prompt("请输入员工名单文件路径(CSV/TXT): ").strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except (ValueError, OSError) as error:
            print(f"导入失败：{error}")
            return
        print(f"导入成功，共导入 {len(employees)} 人。")
        self.employee_manager.print_statistics()

    def show_statistics(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        self.employee_manager.print_statistics()

    def preview_employees(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        order = _prompt("排序方式 (1-工龄升序  2-工龄降序): ")
        if order not in ("1", "2"):
            print("无效选项。")
            return
        self.employee_manager.print_preview(descending=(order == "2"))

    def query_employee(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        emp_id = _prompt("请输入员工编号: ")
        emp = self.employee_manager.query_by_id(emp_id)
        if emp is None:
            print(f"未找到员工编号为 {emp_id} 的员工。")
            return
        print(format_table(
            ["姓名", "员工编号", "部门", "积分", "工龄(月)"],
            [[emp["name"], emp["employee_id"], emp["employee_id"][:2],
              emp["score"], emp["tenure"]]],
        ))

    def configure_rules(self):
        if self.rule_config.configure_interactive() and self.employees:
            if _prompt("是否立即开始抽奖? (y/n): ").lower() in ("y", "yes", "是"):
                self._run_draw()

    def execute_draw(self):
        if not self.employees:
            print("请先导入员工名单。")
            return
        if not self.rule_config.confirmed or not self.rule_config.prizes:
            print("请先配置并确认抽奖规则（选项 5）。")
            return
        print(self.rule_config.summary_text())
        if _prompt("确认开始抽奖? (y/n): ").lower() not in ("y", "yes", "是"):
            print("已取消抽奖。")
            return
        self._run_draw()

    def _run_draw(self):
        results = self.engine.execute_lottery(self.employees, self.rule_config.prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成。可通过选项 7 查看结果，选项 8 查看公平性报告。")

    def view_results(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.employees)

    def save_report(self):
        if not self.has_results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employees)
        print(f"结果报告已保存至：{path}")


def main():
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
