"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.employee_list import EmployeeList, EmployeeImportError  # noqa: E402
from modules.rule_config import LotteryRuleConfig, RuleConfigError  # noqa: E402
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402


MENU_TEXT = """
========== 成都青羊区一区抽奖系统 ==========
1. 导入员工名单（CSV/文本）
2. 查看名单统计摘要
3. 预览名单（工龄前10，升序/降序）
4. 按工号查询员工
5. 配置抽奖规则
6. 执行抽奖
7. 查看抽奖结果
8. 查看公平性报告
9. 保存抽奖结果与报告（TXT）
0. 退出
============================================"""

RULE_MENU_TEXT = """
---------- 抽奖规则配置 ----------
1. 添加奖项（最多5个）
2. 调整奖项抽取顺序
3. 查看规则摘要并确认
0. 返回主菜单
----------------------------------"""

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


def ask(prompt):
    return input(prompt).strip()


def ask_positive_int(prompt):
    value = ask(prompt)
    if not re.fullmatch(r"\d+", value) or int(value) <= 0:
        raise ValueError("请输入正整数。")
    return int(value)


def ask_yes_no(prompt):
    return ask(prompt).lower() in ("y", "yes", "是")


class LotterySystem:
    """Interactive controller wiring together all modules."""

    def __init__(self):
        self.employees = EmployeeList()
        self.rule = LotteryRuleConfig()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None
        self._handlers = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.view_results,
            "8": self.view_fairness_report,
            "9": self.save_results,
        }

    def run(self):
        print("欢迎使用成都青羊区一区抽奖系统。")
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能: ")
            if choice == "0":
                print("已退出系统。")
                break
            handler = self._handlers.get(choice)
            if handler is None:
                print("无效的选项，请重新输入。")
                continue
            try:
                handler()
            except (EmployeeImportError, RuleConfigError, ValueError, OSError) as error:
                print(f"错误: {error}")
            except (KeyboardInterrupt, EOFError):
                print("\n已退出系统。")
                break

    def _require_employees(self):
        if not self.employees.is_loaded():
            raise ValueError("请先导入员工名单。")

    def import_employees(self):
        path = ask("请输入员工名单文件路径: ")
        count = self.employees.import_file(path)
        self.results = None
        self.rule.confirmed = False
        print(f"导入成功，共 {count} 人。")

    def show_summary(self):
        self._require_employees()
        print(self.employees.format_summary())

    def preview_employees(self):
        self._require_employees()
        choice = ask("排序方式 (1: 工龄升序, 2: 工龄降序): ")
        order = "desc" if choice == "2" else "asc"
        rows = self.employees.preview(order)
        print(f"{'No.':>4}  {'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for index, e in enumerate(rows, 1):
            print(f"{index:>4}  {e['name']:<12}{e['employee_id']:<14}{e['department']:<6}"
                  f"{e['score']:>8}{e['tenure']:>11}")

    def query_employee(self):
        self._require_employees()
        employee_id = ask("请输入员工编号: ")
        found = self.employees.find_by_id(employee_id)
        if found is None:
            print("未找到该员工编号。")
            return
        print(f"姓名: {found['name']}\n员工编号: {found['employee_id']}\n"
              f"部门: {found['department']}\n参与积分: {found['score']}\n工龄(月): {found['tenure']}")

    def configure_rules(self):
        while True:
            print(RULE_MENU_TEXT)
            choice = ask("请选择: ")
            if choice == "0":
                break
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                self._adjust_order()
            elif choice == "3":
                self._review_and_confirm()
            else:
                print("无效的选项，请重新输入。")

    def _add_prize(self):
        if self.rule.total_prizes() >= LotteryRuleConfig.MAX_PRIZES:
            raise RuleConfigError(f"奖项数量最多为 {LotteryRuleConfig.MAX_PRIZES} 个。")
        name = ask("请输入奖项名称: ")
        quantity = ask_positive_int("请输入奖项数量（正整数）: ")
        print("权重规则: 1. 统一权重  2. 积分权重  3. 工龄权重")
        weight_choice = ask("请选择权重规则 (1/2/3): ")
        if weight_choice not in WEIGHT_CHOICES:
            raise RuleConfigError("权重规则选择无效。")
        allow_duplicate = ask_yes_no("是否允许重复中奖？(y/n): ")
        self.rule.add_prize(name, quantity, WEIGHT_CHOICES[weight_choice], allow_duplicate)
        print("奖项添加成功。")

    def _adjust_order(self):
        if not self.rule.prizes:
            raise RuleConfigError("尚未配置奖项。")
        for prize in self.rule.prizes:
            print(f"  {prize['draw_order']}. {prize['name']}")
        position = ask_positive_int("请输入要调整的奖项序号: ") - 1
        direction = ask("移动方向 (u: 上移, d: 下移): ").lower()
        if direction == "u":
            self.rule.move_prize(position, -1)
        elif direction == "d":
            self.rule.move_prize(position, 1)
        else:
            raise RuleConfigError("移动方向无效，请输入 u 或 d。")
        print("抽取顺序已调整。")

    def _review_and_confirm(self):
        print(self.rule.summary_text())
        if not self.rule.prizes:
            return
        if self.rule.has_repeat_winner_risk():
            print("警告: 存在允许重复中奖的奖项且其后仍有其他奖项，可能出现重复中奖者。")
        if ask_yes_no("确认以上规则并进入抽奖流程？(y/n): "):
            self.rule.confirm()
            print("规则已确认。")
        else:
            print("规则未确认。")

    def run_draw(self):
        self._require_employees()
        if not self.rule.confirmed:
            raise RuleConfigError("请先配置并确认抽奖规则。")
        prizes = self.rule.get_draw_prizes()
        self.results = self.engine.execute_lottery(self.employees.employees, prizes)
        self.display.set_results(self.results)
        print("抽奖完成。")
        self.display.display_results()

    def view_results(self):
        if self.results is None:
            raise ValueError("尚未执行抽奖。")
        self.display.set_results(self.results)
        self.display.display_results()

    def view_fairness_report(self):
        if self.results is None:
            raise ValueError("尚未执行抽奖。")
        self._require_employees()
        self.display.set_results(self.results)
        self.display.display_fairness_report(self.employees.employees)

    def save_results(self):
        if self.results is None:
            raise ValueError("尚未执行抽奖。")
        self._require_employees()
        self.display.set_results(self.results)
        path = self.display.save_report(self.employees.employees)
        print(f"结果与报告已保存至: {path}")


def main():
    LotterySystem().run()


if __name__ == "__main__":
    main()
