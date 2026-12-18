"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list import EmployeeList  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.lottery_rule import LotteryRule  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import EmployeeFileError  # noqa: E402

MAIN_MENU = """
==============================================
 Cheng Qingdao District 1 Lottery System
==============================================
 1. 导入员工名单
 2. 查看名单统计摘要
 3. 预览名单（按工龄排序，前 10 条）
 4. 按员工编号查询
 5. 配置抽奖规则并开始抽奖
 6. 查看抽奖结果
 7. 查看公平性报告
 8. 保存结果与报告为 TXT
 0. 退出
=============================================="""

RULE_MENU = """
---------- 奖项配置 ----------
 a. 添加奖项（最多 5 个）
 m. 调整奖项顺序
 d. 删除奖项
 c. 完成配置并进入抽奖
 b. 返回主菜单"""


class LotteryApp:
    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_results = False

    def run(self):
        while True:
            try:
                print(MAIN_MENU)
                choice = input("请选择操作: ").strip()
                if choice == "1":
                    self.import_list()
                elif choice == "2":
                    self.show_summary()
                elif choice == "3":
                    self.show_preview()
                elif choice == "4":
                    self.query_employee()
                elif choice == "5":
                    self.configure_and_draw()
                elif choice == "6":
                    self.view_results()
                elif choice == "7":
                    self.view_fairness()
                elif choice == "8":
                    self.save_outputs()
                elif choice == "0":
                    print("再见！")
                    break
                else:
                    print("无效选项，请重新输入。")
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break

    def import_list(self):
        path = input("请输入员工名单文件路径（CSV/文本）: ").strip().strip('"')
        try:
            count = self.employee_list.import_file(path)
        except EmployeeFileError as exc:
            print(f"导入失败，已终止导入：{exc}")
            return
        print(f"导入成功，共 {count} 人。")
        for line in self.employee_list.summary_lines():
            print(line)

    def show_summary(self):
        for line in self.employee_list.summary_lines():
            print(line)

    def show_preview(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        order = input("排序方式 (a=升序 / d=降序，默认升序): ").strip().lower()
        for line in self.employee_list.preview_lines(descending=(order == "d")):
            print(line)

    def query_employee(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        employee_id = input("请输入员工编号: ").strip()
        employee = self.employee_list.query(employee_id)
        if employee is None:
            print(f"未找到员工编号 {employee_id} 的记录。")
            return
        print(f"姓名: {employee['name']} | 员工编号: {employee['employee_id']} | "
              f"部门: {employee['employee_id'][:2]} | 参与积分: {employee['score']} | "
              f"工龄(月): {employee['tenure']}")

    def configure_and_draw(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        rule = LotteryRule()
        while True:
            self._print_prizes(rule)
            print(RULE_MENU)
            choice = input("请选择: ").strip().lower()
            try:
                if choice == "a":
                    self._add_prize(rule)
                elif choice == "m":
                    self._move_prize(rule)
                elif choice == "d":
                    self._delete_prize(rule)
                elif choice == "c":
                    if rule.total_prizes == 0:
                        print("请至少配置一个奖项。")
                        continue
                    for line in rule.summary_lines():
                        print(line)
                    confirm = input("确认开始抽奖? (y/n): ").strip().lower()
                    if confirm == "y":
                        rule.confirm()
                        self._run_draw(rule)
                        return
                elif choice == "b":
                    return
                else:
                    print("无效选项。")
            except ValueError as exc:
                print(f"配置错误：{exc}")

    @staticmethod
    def _print_prizes(rule):
        print(f"当前奖项（共 {rule.total_prizes} 个）:")
        for index, prize in enumerate(rule.prizes, start=1):
            print(f"  {index}. {prize['name']} x{prize['quantity']} | "
                  f"{LotteryRule.WEIGHT_LABELS[prize['weight_rule']]} | "
                  f"{'允许重复' if prize['allow_duplicate'] else '不允许重复'}")

    @staticmethod
    def _add_prize(rule):
        if rule.total_prizes >= LotteryRule.MAX_PRIZES:
            print(f"已达到最多 {LotteryRule.MAX_PRIZES} 个奖项。")
            return
        name = input("奖项名称（唯一）: ")
        quantity_text = input("奖项数量（正整数）: ").strip()
        if not quantity_text.isdigit():
            print("奖项数量必须为正整数。")
            return
        print("权重规则: 1=统一权重  2=积分权重  3=工龄权重")
        weight_choice = input("请选择权重规则 (1/2/3): ").strip()
        weight_map = {"1": "equal", "2": "score", "3": "tenure"}
        if weight_choice not in weight_map:
            print("无效的权重规则。")
            return
        repeat_text = input("是否允许重复中奖? (y/n): ").strip().lower()
        if repeat_text not in ("y", "n"):
            print("请输入 y 或 n。")
            return
        rule.add_prize(name, int(quantity_text), weight_map[weight_choice], repeat_text == "y")
        print("奖项已添加。")

    @staticmethod
    def _move_prize(rule):
        if rule.total_prizes < 2:
            print("奖项少于 2 个，无需调整顺序。")
            return
        source = input("要移动的奖项序号: ").strip()
        target = input("移动到的目标序号: ").strip()
        if not (source.isdigit() and target.isdigit()):
            print("序号必须为数字。")
            return
        rule.move_prize(int(source), int(target))
        print("顺序已调整。")

    @staticmethod
    def _delete_prize(rule):
        position = input("要删除的奖项序号: ").strip()
        if not position.isdigit():
            print("序号必须为数字。")
            return
        rule.remove_prize(int(position))
        print("奖项已删除。")

    def _run_draw(self, rule):
        prizes = rule.as_engine_prizes()
        try:
            results = self.engine.execute_lottery(self.employee_list.employees, prizes)
        except ValueError as exc:
            print(f"抽奖失败：{exc}")
            return
        self.display.set_results(results)
        self.has_results = True
        print("\n抽奖完成！结果如下：")
        self.display.display_results(colored=True)

    def view_results(self):
        if not self.has_results:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results(colored=True)

    def view_fairness(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_outputs(self):
        if not self.has_results:
            print("尚无抽奖结果，请先执行抽奖。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
