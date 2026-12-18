"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeList, EmployeeImportError  # noqa: E402
from modules.lottery_rule import (  # noqa: E402
    LotteryRule,
    MAX_PRIZES,
    WEIGHT_RULE_NAMES,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        raise SystemExit(0)


def ask_positive_int(prompt):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
            if value > 0:
                return value
        except ValueError:
            pass
        print("请输入正整数。")


def ask_yes_no(prompt):
    while True:
        text = ask(prompt + " (y/n): ").lower()
        if text in ("y", "yes", "是"):
            return True
        if text in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay(output_dir=os.getcwd())
        self.draw_done = False

    def run(self):
        print("========================================")
        print(" 成都青羊区一区抽奖系统 / Lottery System")
        print("========================================")
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rule,
            "6": self.execute_draw,
            "7": self.show_results,
            "8": self.show_fairness,
            "9": self.save_results,
        }
        while True:
            print("\n主菜单：")
            print(" 1. 导入员工名单")
            print(" 2. 查看名单统计")
            print(" 3. 预览名单（工龄排序前10条）")
            print(" 4. 按工号查询员工")
            print(" 5. 配置抽奖规则")
            print(" 6. 执行抽奖")
            print(" 7. 查看抽奖结果")
            print(" 8. 查看公平性报告")
            print(" 9. 保存结果为TXT文件")
            print(" 0. 退出")
            choice = ask("请选择功能: ")
            if choice == "0":
                print("感谢使用，再见！")
                return
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新选择。")
                continue
            action()

    # ------------------------------------------------------- employee list
    def import_employees(self):
        path = ask("请输入名单文件路径（CSV/文本）: ")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as error:
            print(f"导入失败：{error}")
            return
        self.draw_done = False
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        print(f"导入成功，共 {count} 人。")
        print(self.employee_list.format_summary())

    def require_employees(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return False
        return True

    def show_summary(self):
        if self.require_employees():
            print(self.employee_list.format_summary())

    def preview_employees(self):
        if not self.require_employees():
            return
        descending = ask_yes_no("按工龄降序排列?") 
        rows = self.employee_list.preview(descending=descending)
        order = "降序" if descending else "升序"
        print(f"工龄{order}预览（前 {len(rows)} 条）：")
        print(f"{'序号':<5}{'姓名':<12}{'工号':<12}{'积分':>8}{'工龄(月)':>10}")
        for index, employee in enumerate(rows, start=1):
            print(
                f"{index:<5}{employee.name:<12}{employee.employee_id:<12}"
                f"{employee.participation_points:>8}{employee.length_of_employment_months:>10}"
            )

    def query_employee(self):
        if not self.require_employees():
            return
        employee_id = ask("请输入工号: ")
        employee = self.employee_list.query_by_id(employee_id)
        if employee is None:
            print("未找到该工号对应的员工。")
            return
        print(f"姓名：{employee.name}")
        print(f"工号：{employee.employee_id}")
        print(f"部门代码：{employee.department_code}")
        print(f"参与积分：{employee.participation_points}")
        print(f"工龄（月）：{employee.length_of_employment_months}")

    # ------------------------------------------------------- rule config
    def configure_rule(self):
        if not self.require_employees():
            return
        print("权重规则说明：")
        print(LotteryRule.describe_weight_rules())
        while True:
            print("\n规则配置菜单：")
            print(" 1. 添加奖项")
            print(" 2. 删除奖项")
            print(" 3. 调整奖项顺序")
            print(" 4. 查看当前规则")
            print(" 5. 完成配置并确认")
            print(" 0. 返回主菜单")
            choice = ask("请选择: ")
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._remove_prize()
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                print(self.rule.summary_text())
            elif choice == "5":
                if self._finish_rule_configuration():
                    return
            else:
                print("无效选项。")

    def _add_prize(self):
        if self.rule.total_prizes >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return
        name = ask("奖项名称: ")
        quantity = ask_positive_int("奖项数量（正整数）: ")
        print("权重规则：1. 均匀加权  2. 积分加权  3. 工龄加权")
        weight = ""
        while weight not in WEIGHT_CHOICES:
            weight = ask("请选择权重规则 (1/2/3): ")
        allow_duplicate = ask_yes_no("是否允许重复中奖?")
        try:
            prize = self.rule.add_prize(name, quantity, WEIGHT_CHOICES[weight], allow_duplicate)
            print(f"已添加奖项：{prize.name}（顺序 {prize.order}）")
        except ValueError as error:
            print(f"添加失败：{error}")

    def _remove_prize(self):
        if not self.rule.prizes:
            print("当前没有奖项。")
            return
        print(self.rule.summary_text())
        index = ask_positive_int("请输入要删除的奖项顺序号: ") - 1
        try:
            removed = self.rule.remove_prize(index)
            print(f"已删除奖项：{removed.name}")
        except ValueError as error:
            print(f"删除失败：{error}")

    def _move_prize(self):
        if len(self.rule.prizes) < 2:
            print("奖项少于两个，无需调整顺序。")
            return
        print(self.rule.summary_text())
        from_index = ask_positive_int("请输入要移动的奖项顺序号: ") - 1
        to_index = ask_positive_int("请输入目标顺序号: ") - 1
        try:
            self.rule.move_prize(from_index, to_index)
            print("奖项顺序已调整。")
        except ValueError as error:
            print(f"调整失败：{error}")

    def _finish_rule_configuration(self):
        if not self.rule.prizes:
            print("请至少配置一个奖项。")
            return False
        print(self.rule.summary_text())
        if not ask_yes_no("确认以上规则并进入抽奖流程?"):
            return False
        self.rule.confirm()
        print("规则已确认，可在主菜单选择「执行抽奖」。")
        return True

    # ------------------------------------------------------- draw
    def execute_draw(self):
        if not self.require_employees():
            return
        if not self.rule.confirmed:
            print("请先在「配置抽奖规则」中完成配置并确认。")
            return
        employees = self.employee_list.to_engine_dicts()
        prizes = self.rule.to_engine_dicts()
        results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(results)
        self.draw_done = True
        print("抽奖完成。")
        for prize_name, message in self.engine.termination_messages.items():
            print(f"[{prize_name}] {message}")

    def show_results(self):
        if not self.draw_done:
            print("尚未执行抽奖。")
            return
        self.display.show_results()

    def show_fairness(self):
        if not self.draw_done:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_list.to_engine_dicts())

    def save_results(self):
        if not self.draw_done:
            print("尚未执行抽奖，无可保存的结果。")
            return
        try:
            path = self.display.save_report(self.employee_list.to_engine_dicts())
            print(f"结果已保存至：{path}")
        except OSError as error:
            print(f"保存失败：{error}")


def main():
    try:
        LotteryApp().run()
    except KeyboardInterrupt:
        print("\n已退出。")


if __name__ == "__main__":
    main()
