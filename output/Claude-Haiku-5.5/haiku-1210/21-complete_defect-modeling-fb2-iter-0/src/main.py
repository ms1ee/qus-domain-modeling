"""Entry point: interactive command-line interface for the lottery system."""

import os
import sys

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from modules.employee_list import EmployeeList, EmployeeImportError  # noqa: E402
from modules.lottery_rule import (  # noqa: E402
    LotteryRule,
    RuleConfigError,
    MAX_PRIZES,
    WEIGHT_RULE_LABELS,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402

WEIGHT_CHOICES = {"1": "equal", "2": "score", "3": "tenure"}


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.results = None

    # ------------------------------------------------------------------ #
    # Input helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _ask(prompt: str) -> str:
        try:
            return input(prompt).strip()
        except EOFError:
            print()
            sys.exit(0)

    def _ask_yes_no(self, prompt: str) -> bool:
        answer = self._ask(prompt).lower()
        return answer in ("y", "yes", "是")

    def _ask_int(self, prompt: str):
        text = self._ask(prompt)
        try:
            return int(text)
        except ValueError:
            print("输入无效，请输入整数。")
            return None

    @staticmethod
    def _print_employees(employees):
        print(f"{'序号':>4}  {'姓名':<10} {'工号':<12} {'部门':<4} {'积分':>6} {'工龄(月)':>8}")
        for index, employee in enumerate(employees, start=1):
            print(
                f"{index:>4}  {employee.name:<10} {employee.employee_id:<12} "
                f"{employee.department_code:<4} {employee.participation_points:>6} "
                f"{employee.length_of_employment_months:>8}"
            )

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        actions = {
            "1": self.import_employees,
            "2": self.show_summary,
            "3": self.preview_employees,
            "4": self.query_employee,
            "5": self.configure_rules,
            "6": self.run_draw,
            "7": self.show_results,
            "8": self.show_fairness_report,
            "9": self.save_outputs,
        }
        while True:
            self._print_menu()
            choice = self._ask("请选择操作：")
            if choice == "0":
                print("感谢使用，再见！")
                break
            action = actions.get(choice)
            if action is None:
                print("无效选项，请重新选择。")
                continue
            action()

    @staticmethod
    def _print_menu():
        print()
        print("===== 成都市青羊区一区抽奖系统 =====")
        print("1. 导入员工名单")
        print("2. 查看统计摘要")
        print("3. 预览员工记录（按工龄排序）")
        print("4. 按工号查询员工")
        print("5. 配置抽奖规则")
        print("6. 执行抽奖")
        print("7. 查看抽奖结果")
        print("8. 查看公平性报告")
        print("9. 保存结果与公平性报告（TXT）")
        print("0. 退出")

    # ------------------------------------------------------------------ #
    # Employee list actions
    # ------------------------------------------------------------------ #
    def import_employees(self):
        path = self._ask("请输入员工名单文件路径（CSV/TXT）：")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共导入 {count} 名员工。")
        print(self.employee_list.format_summary())

    def show_summary(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        print(self.employee_list.format_summary())

    def preview_employees(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        print("1. 工龄降序（最长工龄优先）")
        print("2. 工龄升序（最短工龄优先）")
        choice = self._ask("请选择排序方式：")
        if choice not in ("1", "2"):
            print("无效选项。")
            return
        ascending = choice == "2"
        self._print_employees(self.employee_list.preview_by_tenure(ascending=ascending, limit=10))

    def query_employee(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        employee_id = self._ask("请输入要查询的工号：")
        employee = self.employee_list.find_by_id(employee_id)
        if employee is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        self._print_employees([employee])

    # ------------------------------------------------------------------ #
    # Rule configuration
    # ------------------------------------------------------------------ #
    def configure_rules(self):
        while True:
            print()
            print("----- 抽奖规则配置 -----")
            print("1. 添加奖项")
            print("2. 调整奖项顺序")
            print("3. 查看规则摘要并确认")
            print("0. 返回主菜单")
            choice = self._ask("请选择操作：")
            if choice == "0":
                return
            if choice == "1":
                self.add_prize()
            elif choice == "2":
                self.reorder_prizes()
            elif choice == "3":
                self.review_and_confirm_rules()
            else:
                print("无效选项，请重新选择。")

    def add_prize(self):
        if self.rule.total_prizes >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return

        name = self._ask("奖项名称：")
        quantity = self._ask_int("奖项人数（正整数）：")
        if quantity is None or quantity <= 0:
            print("奖项人数必须为正整数。")
            return

        print("加权规则：")
        print("  1. 均匀加权（每人概率相同）")
        print("  2. 积分加权（概率与参与积分成正比）")
        print("  3. 工龄加权（概率与工龄成正比）")
        choice = self._ask("请选择加权规则 [1/2/3]：")
        if choice not in WEIGHT_CHOICES:
            print("无效的加权规则选项。")
            return

        allow_duplicate = self._ask_yes_no("是否允许重复中奖？(y/n)：")

        try:
            self.rule.add_prize(name, quantity, WEIGHT_CHOICES[choice], allow_duplicate)
        except RuleConfigError as exc:
            print(f"添加失败：{exc}")
            return
        print(f"已添加奖项：{name}（{WEIGHT_RULE_LABELS[WEIGHT_CHOICES[choice]]}）")

    def reorder_prizes(self):
        prizes = self.rule.prizes
        if len(prizes) < 2:
            print("奖项数量不足两个，无需调整顺序。")
            return
        for position, prize in enumerate(prizes, start=1):
            print(f"  {position}. {prize.name}")
        source = self._ask_int("请输入要移动的奖项序号：")
        target = self._ask_int("请输入移动到的目标序号：")
        if source is None or target is None:
            return
        try:
            self.rule.move_prize(source - 1, target - 1)
        except RuleConfigError as exc:
            print(f"调整失败：{exc}")
            return
        print("奖项顺序已调整。")

    def review_and_confirm_rules(self):
        if self.rule.total_prizes == 0:
            print("尚未添加任何奖项。")
            return

        print(self.rule.summary_text())

        if self.rule.has_repeat_winner_risk():
            print("警告：存在重复中奖风险——允许重复中奖的奖项可能使同一员工在多个奖项中中奖。")

        employees = self.employee_list.employees
        if employees:
            needed = sum(prize.quantity for prize in self.rule.prizes)
            if needed > len(employees):
                print(f"提示：奖项总人数（{needed}）超过员工人数（{len(employees)}），部分奖项可能无法抽取。")

        if self._ask_yes_no("确认以上规则并进入抽奖流程？(y/n)："):
            self.rule.confirm()
            print("规则已确认，可以执行抽奖。")
        else:
            print("规则未确认。")

    # ------------------------------------------------------------------ #
    # Draw and results
    # ------------------------------------------------------------------ #
    def run_draw(self):
        if not self.employee_list.employees:
            print("请先导入员工名单。")
            return
        if not self.rule.confirmed:
            print("请先配置并确认抽奖规则。")
            return

        employee_dicts = [employee.to_engine_dict() for employee in self.employee_list.employees]
        self.results = self.engine.execute_lottery(employee_dicts, self.rule.to_engine_prizes())
        self.display.set_results(self.results)
        print("抽奖完成。可通过菜单查看结果、公平性报告或保存文件。")

    def show_results(self):
        if self.results is None:
            print("尚未执行抽奖。")
            return
        self.display.display_results()

    def show_fairness_report(self):
        if self.results is None:
            print("尚未执行抽奖。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_outputs(self):
        if self.results is None:
            print("尚未执行抽奖。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果与公平性报告已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
