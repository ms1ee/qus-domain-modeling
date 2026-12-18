"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

from modules.employee_list import EmployeeList
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import (
    MAX_PRIZES,
    WEIGHT_RULE_OPTIONS,
    LotteryRule,
    LotteryRuleError,
)
from modules.result_display import ResultDisplay
from utils.file_utils import EmployeeFileFormatError

MENU_TEXT = """
========== 城阳区1区抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览员工名单（按工龄排序，前10条）
4. 按工号查询员工
5. 配置奖项并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存抽奖结果为TXT文件
0. 退出
========================================"""

RULE_MENU_TEXT = """
---- 奖项配置 ----
1. 添加奖项
2. 调整奖项顺序
3. 删除奖项
4. 确认规则并开始抽奖
0. 返回主菜单"""


def ask(prompt):
    return input(prompt).strip()


def ask_int(prompt, minimum=1):
    while True:
        text = ask(prompt)
        try:
            value = int(text)
        except ValueError:
            print("请输入整数。")
            continue
        if value < minimum:
            print(f"请输入不小于 {minimum} 的整数。")
            continue
        return value


def ask_yes_no(prompt):
    return ask(prompt).lower() in ("y", "yes", "是")


def choose_weight_rule():
    for key, (_, label) in WEIGHT_RULE_OPTIONS.items():
        print(f"  {key}. {label}")
    while True:
        choice = ask("请选择权重规则（1/2/3）：")
        if choice in WEIGHT_RULE_OPTIONS:
            return WEIGHT_RULE_OPTIONS[choice][0]
        print("无效选择，请重新输入。")


def print_employee_table(employees):
    print(f"{'No.':>4}  {'姓名':<10}{'工号':<12}{'部门':<6}{'积分':>8}{'工龄(月)':>10}")
    for index, employee in enumerate(employees, start=1):
        print(
            f"{index:>4}  {employee['name']:<10}{employee['employee_id']:<12}"
            f"{employee['employee_id'][:2]:<6}{employee['score']:>8}{employee['tenure']:>10}"
        )


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.rule = LotteryRule()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.has_draw = False

    def run(self):
        while True:
            print(MENU_TEXT)
            choice = ask("请选择功能：")
            try:
                if choice == "1":
                    self.import_employees()
                elif choice == "2":
                    self.show_summary()
                elif choice == "3":
                    self.preview_employees()
                elif choice == "4":
                    self.query_employee()
                elif choice == "5":
                    self.configure_and_draw()
                elif choice == "6":
                    self.view_results()
                elif choice == "7":
                    self.view_fairness_report()
                elif choice == "8":
                    self.save_results()
                elif choice == "0":
                    print("已退出系统。")
                    return
                else:
                    print("无效选项，请重新输入。")
            except EOFError:
                print("\n已退出系统。")
                return

    def _require_employees(self):
        if not self.employee_list.is_loaded:
            print("尚未导入员工名单，请先执行“导入员工名单”。")
            return False
        return True

    def import_employees(self):
        path = ask("请输入员工名单文件路径（CSV/TXT）：")
        try:
            count = self.employee_list.import_file(path)
        except EmployeeFileFormatError as exc:
            print(f"导入失败：{exc}")
            return
        self.has_draw = False
        print(f"导入成功，共导入 {count} 名员工。")
        for line in self.employee_list.summary_lines():
            print(line)

    def show_summary(self):
        if not self._require_employees():
            return
        for line in self.employee_list.summary_lines():
            print(line)

    def preview_employees(self):
        if not self._require_employees():
            return
        choice = ""
        while choice not in ("1", "2"):
            choice = ask("排序方式（1：工龄升序，2：工龄降序）：")
        descending = choice == "2"
        print_employee_table(self.employee_list.preview(descending=descending))

    def query_employee(self):
        if not self._require_employees():
            return
        employee_id = ask("请输入要查询的工号：")
        employee = self.employee_list.query_by_id(employee_id)
        if employee is None:
            print("未找到该工号对应的员工。")
            return
        print(f"姓名：{employee['name']}")
        print(f"工号：{employee['employee_id']}")
        print(f"部门（工号前两位）：{employee['employee_id'][:2]}")
        print(f"参与积分：{employee['score']}")
        print(f"工龄（月）：{employee['tenure']}")

    def configure_and_draw(self):
        if not self._require_employees():
            return
        while True:
            for line in self.rule.summary_lines():
                print(line)
            print(RULE_MENU_TEXT)
            choice = ask("请选择操作：")
            if choice == "1":
                self.add_prize_flow()
            elif choice == "2":
                self.reorder_prize_flow()
            elif choice == "3":
                self.remove_prize_flow()
            elif choice == "4":
                if not self.rule.prizes:
                    print("请至少添加一个奖项。")
                    continue
                if self.confirm_and_draw():
                    return
            elif choice == "0":
                return
            else:
                print("无效选项，请重新输入。")

    def add_prize_flow(self):
        if self.rule.total_prizes >= MAX_PRIZES:
            print(f"最多只能添加 {MAX_PRIZES} 个奖项。")
            return
        name = ask("请输入奖项名称：")
        quantity = ask_int("请输入奖项数量（正整数）：")
        print("请选择权重规则：")
        weight_rule = choose_weight_rule()
        allow_duplicate = ask_yes_no("是否允许重复中奖？（y/n）：")
        try:
            self.rule.add_prize(name, quantity, weight_rule, allow_duplicate)
            print("奖项添加成功。")
        except LotteryRuleError as exc:
            print(f"添加失败：{exc}")

    def _print_prize_list(self):
        if not self.rule.prizes:
            print("当前没有奖项。")
            return
        for index, prize in enumerate(self.rule.prizes, start=1):
            print(f"  {index}. {prize.name}（名额 {prize.quantity}）")

    def reorder_prize_flow(self):
        if self.rule.total_prizes < 2:
            print("奖项数量不足两个，无需调整顺序。")
            return
        self._print_prize_list()
        size = self.rule.total_prizes
        from_pos = ask_int("请输入要移动的奖项序号：")
        to_pos = ask_int("请输入移动到的目标序号：")
        if from_pos > size or to_pos > size:
            print("奖项序号无效。")
            return
        try:
            self.rule.move_prize(from_pos - 1, to_pos - 1)
            print("奖项顺序已调整。")
        except LotteryRuleError as exc:
            print(f"调整失败：{exc}")

    def remove_prize_flow(self):
        if not self.rule.prizes:
            print("当前没有可删除的奖项。")
            return
        self._print_prize_list()
        index = ask_int("请输入要删除的奖项序号：")
        if index > self.rule.total_prizes:
            print("奖项序号无效。")
            return
        try:
            removed = self.rule.remove_prize(index - 1)
            print(f"已删除奖项：{removed.name}")
        except LotteryRuleError as exc:
            print(f"删除失败：{exc}")

    def confirm_and_draw(self):
        """Show the rule summary, ask for confirmation, then run the draw.

        Returns True if the draw was executed.
        """
        for line in self.rule.summary_lines():
            print(line)
        total_quantity = sum(prize.quantity for prize in self.rule.prizes)
        if total_quantity > self.employee_list.total_count and not self.rule.has_repeat_winner_risk():
            print("提醒：奖项总名额超过名单人数，部分奖项可能无法抽出。")
        if not ask_yes_no("确认以上规则并开始抽奖？（y/n）："):
            print("已取消抽奖。")
            return False

        try:
            self.rule.confirm()
        except LotteryRuleError as exc:
            print(f"无法开始抽奖：{exc}")
            return False

        results = self.engine.execute_lottery(
            self.employee_list.employees, self.rule.to_prize_dicts()
        )
        self.display.set_results(results)
        self.has_draw = True
        print("抽奖完成。可通过菜单 6/7/8 查看结果、公平性报告或保存文件。")
        return True

    def view_results(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        if not self.has_draw:
            print("尚无抽奖结果，请先完成抽奖。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"抽奖结果已保存至：{path}")


def main():
    LotteryApp().run()


if __name__ == "__main__":
    main()
