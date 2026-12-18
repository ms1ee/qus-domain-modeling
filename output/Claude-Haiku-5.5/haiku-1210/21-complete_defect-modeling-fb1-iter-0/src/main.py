"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import sys

from modules.employee_list import EmployeeList, ImportFormatError
from modules.lottery_engine import LotteryEngine
from modules.lottery_rule import (
    LotteryRule,
    PrizeConfigError,
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
)
from modules.result_display import ResultDisplay


MENU_TEXT = """
==== 程庆道一区抽奖系统 ====
1. 导入员工名单
2. 查看统计信息
3. 预览员工名单（工龄排序前10条）
4. 按员工编号查询
5. 配置奖项并开始抽奖
6. 查看抽奖结果
7. 查看公平性报告
8. 保存结果为TXT文件
0. 退出
"""


def ask(prompt):
    """Read a stripped line from standard input."""
    return input(prompt).strip()


def ask_yes_no(prompt):
    """Ask a yes/no question and return True for yes."""
    while True:
        answer = ask(prompt).lower()
        if answer in ("y", "yes", "是"):
            return True
        if answer in ("n", "no", "否"):
            return False
        print("请输入 y 或 n。")


def ask_positive_int(prompt):
    """Ask repeatedly until a positive integer is entered."""
    while True:
        text = ask(prompt)
        if text.isdigit() and int(text) > 0:
            return int(text)
        print("请输入正整数。")


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.rule = None
        self.results = None

    def run(self):
        """Run the main menu loop."""
        while True:
            print(MENU_TEXT)
            choice = ask("请选择操作: ")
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
                    print("感谢使用，再见！")
                    break
                else:
                    print("无效的选择，请重新输入。")
            except (EOFError, KeyboardInterrupt):
                print("\n程序已退出。")
                break

    def import_employees(self):
        """Import an employee list file."""
        path = ask("请输入员工名单文件路径 (CSV/TXT): ")
        try:
            count = self.employee_list.import_file(path)
        except ImportFormatError as exc:
            print(f"错误：{exc}")
            return
        print(f"导入成功，共 {count} 名员工。")
        print(self.employee_list.format_summary())

    def _require_employees(self):
        """Return True if an employee list has been loaded; otherwise print a message."""
        if self.employee_list.total_count == 0:
            print("尚未导入员工名单，请先执行导入操作。")
            return False
        return True

    def show_summary(self):
        """Display summary statistics of the employee list."""
        if not self._require_employees():
            return
        print(self.employee_list.format_summary())

    def preview_employees(self):
        """Display the top 10 records sorted by length of employment."""
        if not self._require_employees():
            return
        order = ask("排序方式 (1: 工龄升序, 2: 工龄降序): ")
        ascending = order != "2"
        rows = self.employee_list.preview(ascending=ascending)
        print(f"{'Name':<16}{'ID':<12}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}")
        for emp in rows:
            print(
                f"{emp['name']:<16}{emp['employee_id']:<12}"
                f"{emp['employee_id'][:2]:<6}{emp['score']:>8}{emp['tenure']:>11}"
            )

    def query_employee(self):
        """Query a single employee by employee ID."""
        if not self._require_employees():
            return
        employee_id = ask("请输入员工编号: ")
        emp = self.employee_list.find_by_id(employee_id)
        if emp is None:
            print(f"未找到员工编号 {employee_id}。")
            return
        print(f"姓名: {emp['name']}")
        print(f"员工编号: {emp['employee_id']}")
        print(f"部门: {emp['employee_id'][:2]}")
        print(f"参与积分: {emp['score']}")
        print(f"在职月数: {emp['tenure']}")

    def _collect_prizes(self):
        """Interactively collect up to five prizes. Returns a LotteryRule or None."""
        rule = LotteryRule()
        while True:
            print("\n当前已配置奖项:")
            if rule.prizes:
                for prize in rule.prizes:
                    print(
                        f"  {prize['draw_order']}. {prize['name']} (数量 {prize['quantity']}, "
                        f"{WEIGHT_RULE_LABELS[prize['weight_rule']]})"
                    )
            else:
                print("  (无)")

            name = ask("奖项名称: ")
            quantity = ask_positive_int("奖项数量 (正整数): ")
            print("加权规则: 1-均匀加权  2-积分加权  3-工龄加权")
            weight_key = ""
            while weight_key not in WEIGHT_RULE_CHOICES:
                weight_key = ask("请选择加权规则 (1/2/3): ")
            allow_duplicate = ask_yes_no("是否允许重复中奖? (y/n): ")

            try:
                rule.add_prize(name, quantity, WEIGHT_RULE_CHOICES[weight_key], allow_duplicate)
            except PrizeConfigError as exc:
                print(f"错误：{exc}")
                continue

            if len(rule.prizes) >= LotteryRule.MAX_PRIZES:
                print(f"已达到最大奖项数 {LotteryRule.MAX_PRIZES}。")
                break
            if not ask_yes_no("是否继续添加奖项? (y/n): "):
                break
        return rule if rule.prizes else None

    def _adjust_order(self, rule):
        """Let the user move prizes to adjust the draw order."""
        while True:
            print(rule.summary_text())
            source = ask("输入要移动的奖项序号 (留空结束): ")
            if not source:
                break
            target = ask("输入目标位置序号: ")
            try:
                rule.move_prize(int(source), int(target))
            except (ValueError, PrizeConfigError) as exc:
                print(f"错误：{exc if isinstance(exc, PrizeConfigError) else '请输入有效的序号。'}")

    def configure_and_draw(self):
        """Configure prizes, show the rule summary, confirm, and run the draw."""
        if not self._require_employees():
            return

        rule = self._collect_prizes()
        if rule is None:
            print("未配置任何奖项，已取消抽奖。")
            return

        if ask_yes_no("是否调整奖项顺序? (y/n): "):
            self._adjust_order(rule)

        print(rule.summary_text())
        if not ask_yes_no("确认规则并开始抽奖? (y/n): "):
            print("已取消抽奖。")
            return

        rule.confirm()
        self.rule = rule

        print("\n开始抽奖...")
        self.results = self.engine.execute_lottery(
            self.employee_list.employees, rule.to_engine_prizes()
        )
        self.display.set_results(self.results)
        print("\n抽奖完成！\n")
        self.display.display_results()
        print()
        self.display.display_fairness_report(self.employee_list.employees)

    def view_results(self):
        """Show the most recent draw results."""
        if not self.results:
            print("暂无抽奖结果。")
            return
        self.display.display_results()

    def view_fairness_report(self):
        """Show the fairness report for the most recent draw."""
        if not self.results:
            print("暂无抽奖结果，无法生成公平性报告。")
            return
        self.display.display_fairness_report(self.employee_list.employees)

    def save_results(self):
        """Save the draw results and fairness report to a TXT file."""
        if not self.results:
            print("暂无抽奖结果，无法保存。")
            return
        path = self.display.save_report(self.employee_list.employees)
        print(f"结果已保存至: {path}")


def main():
    """Program entry point."""
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
