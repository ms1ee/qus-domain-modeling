"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os

from modules.employee_manager import EmployeeManager, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from modules.rule_config import LotteryRuleConfig, configure_interactively
from utils.file_utils import FileUtils

MENU_TEXT = """
==========================================
 Cheng Qingdao District 1 Lottery System
==========================================
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工名单（前10条，按在职月数排序）
4. 按工号查询员工
5. 配置抽奖规则
6. 执行抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存抽奖结果与公平性报告（TXT）
0. 退出
------------------------------------------"""


class LotteryApp:
    """Interactive controller that wires the modules together."""

    def __init__(self):
        self.file_utils = FileUtils()
        self.employee_manager = EmployeeManager(self.file_utils)
        self.rule_config = LotteryRuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(self.file_utils)
        self.draw_done = False

    def run(self):
        handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.view_fairness,
            "9": self.save_outputs,
        }
        while True:
            print(MENU_TEXT)
            try:
                choice = input("请输入选项: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n感谢使用，再见！")
                break
            if choice == "0":
                print("感谢使用，再见！")
                break
            handler = handlers.get(choice)
            if handler is None:
                print("无效选项，请重新输入。")
                continue
            try:
                handler()
            except ImportFormatError as exc:
                print(exc)
            except (OSError, ValueError) as exc:
                print(f"错误: {exc}")
            except (EOFError, KeyboardInterrupt):
                print("\n操作已取消。")

    # ----- Employee list management -------------------------------------

    def import_employees(self):
        path = input("请输入员工名单文件路径（CSV/文本）: ").strip().strip('"')
        if not path:
            print("文件路径不能为空。")
            return
        employees = self.employee_manager.import_file(path)
        self.draw_done = False
        self.display.set_results({})
        print(f"导入成功，共 {len(employees)} 条记录。")
        print(self.employee_manager.format_summary())

    def show_summary(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        print(self.employee_manager.format_summary())

    def preview_employees(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        order_choice = input("排序方式: 1) 升序  2) 降序 [默认2]: ").strip()
        order = "asc" if order_choice == "1" else "desc"
        rows = self.employee_manager.preview(order)
        label = "升序" if order == "asc" else "降序"
        print(f"\n在职月数{label}前{len(rows)}条记录:")
        print(f"{'序号':>4}  {'姓名':<10}  {'工号':<12}  {'部门':<4}  {'积分':>6}  {'在职月数':>8}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:>4}  {employee['name']:<10}  {employee['employee_id']:<12}  "
                f"{EmployeeManager.department_of(employee['employee_id']):<4}  "
                f"{employee['score']:>6}  {employee['tenure']:>8}"
            )

    def query_employee(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        employee_id = input("请输入员工工号: ").strip()
        employee = self.employee_manager.query(employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        print("查询结果:")
        print(f"  姓名: {employee['name']}")
        print(f"  工号: {employee['employee_id']}")
        print(f"  部门: {EmployeeManager.department_of(employee['employee_id'])}")
        print(f"  参与积分: {employee['score']}")
        print(f"  在职月数: {employee['tenure']}")

    # ----- Lottery rules and execution ----------------------------------

    def configure_rules(self):
        confirmed = configure_interactively(self.rule_config)
        if not confirmed:
            return
        print("抽奖规则已确认。")
        if not self.employee_manager.employees:
            print("尚未导入员工名单，请导入后再执行抽奖（选项1）。")
            return
        start_now = input("是否立即开始抽奖? (y/n): ").strip().lower()
        if start_now in ("y", "yes"):
            self.run_draw()

    def run_draw(self):
        if not self.employee_manager.employees:
            print("请先导入员工名单。")
            return
        if not self.rule_config.confirmed:
            print("请先配置并确认抽奖规则（选项5）。")
            return
        employees = self.employee_manager.employees
        prizes = self.rule_config.to_engine_prizes()
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.draw_done = True
        print("\n抽奖完成！")
        self.display.display_results()
        self.display.display_fairness_report(employees)

    # ----- Results, reports and export ----------------------------------

    def view_results(self):
        if not self.draw_done:
            print("尚未执行抽奖。")
            return
        self.display.display_results()

    def view_fairness(self):
        if not self.draw_done:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_outputs(self):
        if not self.draw_done:
            print("尚未执行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"抽奖结果与公平性报告已保存至: {path}")


def main():
    if os.name == "nt":
        os.system("")  # Enable ANSI escape sequences in Windows terminals.
    LotteryApp().run()


if __name__ == "__main__":
    main()
