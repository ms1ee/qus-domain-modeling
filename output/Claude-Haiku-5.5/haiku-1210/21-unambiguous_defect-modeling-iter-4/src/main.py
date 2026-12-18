"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_manager import EmployeeManager, EmployeeImportError
from modules.rule_config import RuleConfigurator
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay


MENU_TEXT = """
========== 承乾青岛一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工名单（按工龄排序，前10条）
4. 按员工编号查询
5. 配置抽奖规则
6. 执行抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存抽奖结果与公平性报告（TXT）
0. 退出
==========================================
"""


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.manager = EmployeeManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.rule = None
        self.has_results = False

    # ------------------------------------------------------------------ helpers
    def _require_list(self) -> bool:
        if not self.manager.is_loaded():
            print("请先导入员工名单。")
            return False
        return True

    def _engine_employees(self) -> list[dict]:
        return [employee.to_engine_dict() for employee in self.manager.employees]

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        print("欢迎使用承乾青岛一区抽奖系统。")
        while True:
            print(MENU_TEXT)
            try:
                choice = input("请选择功能: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                return

            if choice == "0":
                print("感谢使用，再见。")
                return

            actions = {
                "1": self.import_list,
                "2": self.show_statistics,
                "3": self.preview,
                "4": self.query_employee,
                "5": self.configure_rules,
                "6": self.run_draw,
                "7": self.view_results,
                "8": self.show_fairness_report,
                "9": self.save_results,
            }
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新输入。")
                continue
            try:
                action()
            except (EOFError, KeyboardInterrupt):
                print("\n已取消当前操作。")
            except ValueError as exc:
                print(f"操作失败：{exc}")

    # ------------------------------------------------------------------ actions
    def import_list(self) -> None:
        path = input("请输入员工名单文件路径（CSV或TXT，字段：姓名,员工编号,参与积分,工龄月数）: ")
        try:
            employees = self.manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，导入已终止：{exc}")
            return
        print(f"导入成功，共 {len(employees)} 条记录。")
        print(self.manager.format_summary())

    def show_statistics(self) -> None:
        if not self._require_list():
            return
        print(self.manager.format_summary())

    def preview(self) -> None:
        if not self._require_list():
            return
        choice = input("排序方式（1=工龄升序，2=工龄降序）: ").strip()
        if choice == "1":
            order = "asc"
        elif choice == "2":
            order = "desc"
        else:
            print("无效选择。")
            return
        rows = self.manager.preview(order=order, limit=10)
        print(f"{'序号':<4}{'姓名':<12}{'员工编号':<14}{'参与积分':<10}{'工龄(月)':<10}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:<4}{employee.name:<12}{employee.employee_id:<14}"
                f"{employee.participation_points:<10}{employee.length_of_employment_months:<10}"
            )

    def query_employee(self) -> None:
        if not self._require_list():
            return
        employee_id = input("请输入员工编号: ").strip()
        employee = self.manager.find_by_id(employee_id)
        if employee is None:
            print(f"未找到员工编号 {employee_id} 对应的员工。")
            return
        print("=== 员工信息 ===")
        print(f"姓名: {employee.name}")
        print(f"员工编号: {employee.employee_id}")
        print(f"部门代码: {employee.department_code}")
        print(f"参与积分: {employee.participation_points}")
        print(f"工龄(月): {employee.length_of_employment_months}")

    def configure_rules(self) -> None:
        if not self._require_list():
            return
        rule = self.configurator.configure()
        if rule is None:
            print("未配置任何奖项，已取消。")
            return
        self.configurator.adjust_order(rule)
        print(self.configurator.format_summary(rule, self.manager.count()))
        if self.configurator.ask_yes_no("确认以上规则并进入抽奖流程？(y/n): "):
            rule.confirmed = True
            self.rule = rule
            self.has_results = False
            print("规则已确认。可选择功能 6 执行抽奖。")
        else:
            self.rule = None
            print("规则未确认，请重新配置。")

    def run_draw(self) -> None:
        if not self._require_list():
            return
        if self.rule is None or not self.rule.confirmed:
            print("请先配置并确认抽奖规则。")
            return
        if not self.configurator.ask_yes_no("确认开始抽奖？(y/n): "):
            print("已取消抽奖。")
            return
        employees = self._engine_employees()
        prizes = [prize.to_engine_dict() for prize in self.rule.prizes]
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.has_results = True
        print("抽奖完成。")
        self.display.display_results()

    def view_results(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖。")
            return
        self.display.display_results()

    def show_fairness_report(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self._engine_employees())

    def save_results(self) -> None:
        if not self.has_results:
            print("尚未执行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self._engine_employees())
        print(f"结果与报告已保存至: {path}")


def main() -> None:
    LotteryApp().run()


if __name__ == "__main__":
    main()
