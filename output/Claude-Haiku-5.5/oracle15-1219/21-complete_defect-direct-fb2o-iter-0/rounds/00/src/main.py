"""Entry point: command-line interface for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU = """
==============================================
  城阳区一区抽奖系统 (Cheng Qingdao District 1)
==============================================
  1. 导入员工名单
  2. 查看名单统计信息
  3. 预览名单（工龄排序前10条）
  4. 按工号查询员工
  5. 配置抽奖规则并开始抽奖
  6. 查看抽奖结果
  7. 查看公平性报告
  8. 保存抽奖结果与公平性报告
  0. 退出
"""


class LotterySystem:
    """Coordinates the modules through an interactive menu."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.rules = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.employees = []
        self.has_results = False

    def run(self):
        while True:
            print(MENU)
            choice = input("请选择操作：").strip()
            if choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_statistics()
            elif choice == "3":
                self.preview()
            elif choice == "4":
                self.query_employee()
            elif choice == "5":
                self.run_lottery()
            elif choice == "6":
                self.display.display_results()
            elif choice == "7":
                self.show_fairness_report()
            elif choice == "8":
                self.save_outputs()
            elif choice == "0":
                print("感谢使用，再见！")
                break
            else:
                print("无效选择，请重新输入。")

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/文本）：").strip().strip('"')
        try:
            self.employees = self.manager.load_from_file(path)
        except EmployeeImportError as exc:
            print(exc)
            return
        self.has_results = False
        self.display.set_results({})
        print(f"导入成功，共 {len(self.employees)} 条记录。")
        print(self.manager.format_statistics(self.employees))

    def _require_employees(self):
        if not self.employees:
            print("请先导入员工名单。")
            return False
        return True

    def show_statistics(self):
        if self._require_employees():
            print(self.manager.format_statistics(self.employees))

    def preview(self):
        if not self._require_employees():
            return
        order = input("排序方式（1 升序 / 2 降序，默认 1）：").strip()
        print(self.manager.format_preview(self.employees, descending=(order == "2")))

    def query_employee(self):
        if not self._require_employees():
            return
        emp_id = input("请输入工号：").strip()
        e = self.manager.find_by_id(emp_id, self.employees)
        if e is None:
            print("未找到该工号的员工。")
        else:
            print(
                f"姓名：{e['name']}  工号：{e['employee_id']}  部门：{e['employee_id'][:2]}  "
                f"积分：{e['score']}  工龄（月）：{e['tenure']}"
            )

    def run_lottery(self):
        if not self._require_employees():
            return
        confirmed = self.rules.interactive_configure(len(self.employees))
        if not confirmed:
            print("已取消抽奖。")
            return
        prizes = self.rules.get_prizes()
        results = self.engine.execute_lottery(self.employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成！")
        self.display.display_results()

    def show_fairness_report(self):
        if not self._require_employees():
            return
        self.display.display_fairness_report(self.employees)

    def save_outputs(self):
        if not self._require_employees():
            return
        if not self.has_results:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        results_path = self.display.save_results()
        report_path = self.display.save_report(self.employees)
        print(f"抽奖结果已保存：{results_path}")
        print(f"公平性报告已保存：{report_path}")


def main():
    try:
        LotterySystem().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")
        sys.exit(0)


if __name__ == "__main__":
    main()
