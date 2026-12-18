"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_manager import EmployeeManager  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from modules.rule_config import RuleConfig  # noqa: E402


MENU = """
========== 成都青岛第一区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览名单 / 按工号查询
4. 配置抽奖规则
5. 调整奖项顺序
6. 执行抽奖
7. 查看中奖结果
8. 查看公平性报告
9. 保存抽奖结果与报告
0. 退出
=============================================
"""


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    def run(self):
        while True:
            print(MENU)
            choice = input("请选择操作: ").strip()
            if choice == "0":
                print("再见！")
                break
            elif choice == "1":
                self.import_employees()
            elif choice == "2":
                self.show_summary()
            elif choice == "3":
                self.preview_menu()
            elif choice == "4":
                self.configure_rules()
            elif choice == "5":
                self.reorder_prizes()
            elif choice == "6":
                self.run_draw()
            elif choice == "7":
                self.show_results()
            elif choice == "8":
                self.show_fairness()
            elif choice == "9":
                self.save_results()
            else:
                print("无效的选择，请重新输入。")

    # ----- Operations -----

    def import_employees(self):
        path = input("请输入名单文件路径(CSV/TXT): ").strip().strip('"')
        if not path:
            print("文件路径不能为空。")
            return
        self.employee_manager.import_file(path)

    def show_summary(self):
        if not self.employee_manager.has_employees():
            print("尚未导入员工名单。")
            return
        self.employee_manager.print_summary()

    def preview_menu(self):
        if not self.employee_manager.has_employees():
            print("尚未导入员工名单。")
            return
        print("1. 按在职工龄升序预览前10条")
        print("2. 按在职工龄降序预览前10条")
        print("3. 按工号精确查询")
        sub = input("请选择: ").strip()
        if sub == "1":
            self.employee_manager.preview(descending=False)
        elif sub == "2":
            self.employee_manager.preview(descending=True)
        elif sub == "3":
            emp_id = input("请输入工号: ").strip()
            emp = self.employee_manager.query_by_id(emp_id)
            if emp is None:
                print(f"未找到工号为 {emp_id} 的员工。")
            else:
                print("查询结果：")
                print(
                    f"  {emp['name']} | 工号 {emp['employee_id']} | "
                    f"部门 {emp['employee_id'][:2]} | 参与积分 {emp['score']} | "
                    f"工龄 {emp['tenure']}个月"
                )
        else:
            print("无效的选择。")

    def configure_rules(self):
        self.rule_config.interactive_setup()
        if self.rule_config.prizes:
            print()
            print(self.rule_config.summary_text())

    def reorder_prizes(self):
        prizes = self.rule_config.prizes
        if len(prizes) < 2:
            print("奖项数量不足两个，无需调整顺序。")
            return
        print("当前奖项顺序：")
        for idx, prize in enumerate(prizes, 1):
            print(f"  {idx}. {prize['name']}")
        try:
            src = int(input("请输入要移动的奖项序号: ").strip())
            dst = int(input("请输入目标位置序号: ").strip())
            self.rule_config.move_prize(src - 1, dst - 1)
            print("奖项顺序已调整。")
        except ValueError as exc:
            print(f"调整失败：{exc}")

    def run_draw(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单。")
            return
        if not self.rule_config.prizes:
            print("请先配置抽奖规则。")
            return

        print()
        print(self.rule_config.summary_text())
        confirm = input("确认以上规则并开始抽奖? (y/n): ").strip().lower()
        if confirm not in ("y", "yes"):
            print("已取消抽奖。")
            return

        results = self.engine.execute_lottery(
            self.employee_manager.employees,
            self.rule_config.prizes,
        )
        self.results = results
        self.display.set_results(results)
        print("抽奖完成。")

    def show_results(self):
        if self.results is None:
            print("尚未执行抽奖。")
            return
        self.display.display_results()

    def show_fairness(self):
        if self.results is None:
            print("尚未执行抽奖，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employee_manager.employees)

    def save_results(self):
        if self.results is None:
            print("尚未执行抽奖，无可保存的结果。")
            return
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果与报告已保存至: {path}")


def main():
    try:
        LotteryApp().run()
    except (KeyboardInterrupt, EOFError):
        print("\n程序已退出。")


if __name__ == "__main__":
    main()
