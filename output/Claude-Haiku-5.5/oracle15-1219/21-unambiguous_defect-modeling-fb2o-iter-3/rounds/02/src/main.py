"""Entry point: command-line interface of the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeImportError, EmployeeListManager
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import RuleConfigurator

MENU = """
========== 承青岛一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计摘要
3. 预览名单（按工龄排序前10条）
4. 按员工编号查询
5. 配置抽奖规则
6. 执行抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存抽奖结果与报告(TXT)
0. 退出
"""


class LotteryApp:
    """Command-line application wiring all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeListManager()
        self.configurator = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_outputs,
        }
        while True:
            print(MENU)
            choice = input("请选择操作: ").strip()
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新选择。")
                continue
            try:
                handler()
            except (ValueError, OSError) as exc:
                print(f"操作失败: {exc}")

    def import_employees(self):
        path = input("请输入员工名单文件路径(CSV/TXT): ").strip().strip('"')
        try:
            employees = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败，已终止导入: {exc}")
            return
        except (OSError, ValueError) as exc:
            print(f"导入失败，已终止导入: {exc}")
            return
        print(f"导入成功，共 {len(employees)} 人。")
        self.employee_manager.print_summary()

    def show_summary(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        self.employee_manager.print_summary()

    def preview(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        order = input("排序方式: 1. 升序  2. 降序 (默认降序): ").strip()
        self.employee_manager.print_preview(ascending=(order == "1"))

    def query_employee(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        employee_id = input("请输入员工编号: ").strip()
        employee = self.employee_manager.query_by_id(employee_id)
        if employee is None:
            print("未找到该员工编号。")
            return
        print(
            f"姓名: {employee['name']} | 编号: {employee['employee_id']} | "
            f"部门: {employee['employee_id'][:2]} | 积分: {employee['score']} | "
            f"工龄: {employee['tenure']} 个月"
        )

    def configure_rules(self):
        confirmed = self.configurator.configure_interactive()
        if confirmed:
            print("抽奖规则已确认，可以执行抽奖。")

    def run_draw(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        if not self.configurator.is_confirmed:
            print("请先配置并确认抽奖规则。")
            return
        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.configurator.prizes_for_engine(),
        )
        self.display.set_results(results)
        print("\n抽奖完成，结果如下：")
        self.display.display_results()

    def view_results(self):
        if not self.display.results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.display.results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if not self.display.results:
            print("暂无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与公平性报告已保存至: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
