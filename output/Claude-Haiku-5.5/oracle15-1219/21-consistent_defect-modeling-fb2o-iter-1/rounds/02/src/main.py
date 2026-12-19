"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

from modules.employee_list import EmployeeImportError, EmployeeList
from modules.lottery_config import (
    WEIGHT_RULE_CHOICES,
    WEIGHT_RULE_LABELS,
    ConfigurationError,
    LotteryConfiguration,
)
from modules.lottery_engine import LotteryEngine
from modules.result_display import ResultDisplay
from utils.file_utils import FileUtils

MENU_TEXT = """
========== 诚前区1 抽奖系统 ==========
1. 导入员工名单
2. 查看名单统计信息
3. 预览 / 查询员工
4. 配置抽奖规则
5. 执行抽奖
6. 查看抽奖结果与公平性报告
7. 保存结果为TXT文件
0. 退出
"""


def ask(prompt):
    """Read a stripped line of input; exit cleanly on EOF or Ctrl+C."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)


def is_yes(text):
    """Return True for affirmative answers."""
    return text.lower() in ("y", "yes", "是")


class LotteryApp:
    """Interactive application controller."""

    def __init__(self):
        self.employee_list = EmployeeList()
        self.configuration = LotteryConfiguration()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.draw_done = False

    def run(self):
        """Main menu loop."""
        actions = {
            "1": self.import_employees,
            "2": self.employee_list.print_summary,
            "3": self.preview_menu,
            "4": self.configure_rules,
            "5": self.execute_draw,
            "6": self.show_results,
            "7": self.save_results,
        }
        while True:
            print(MENU_TEXT)
            choice = ask("请选择操作：")
            if choice == "0":
                print("感谢使用，再见！")
                return
            action = actions.get(choice)
            if action is None:
                print("无效的选项，请重新选择。")
                continue
            action()

    def import_employees(self):
        """Import an employee list from a CSV/text file."""
        path = ask("请输入员工名单文件路径（CSV/TXT）：").strip('"').strip("'")
        try:
            count = self.employee_list.import_from_file(path)
        except EmployeeImportError as exc:
            print(f"导入失败：{exc}")
            return
        print(f"导入成功，共 {count} 人。")
        self.employee_list.print_summary()
        self.draw_done = False

    def preview_menu(self):
        """Preview top 10 records or query by employee ID."""
        if self.employee_list.total_count == 0:
            print("尚未导入员工名单。")
            return
        print("1. 按工龄升序预览前10条")
        print("2. 按工龄降序预览前10条")
        print("3. 按工号精确查询")
        choice = ask("请选择：")
        if choice == "1":
            self.employee_list.print_preview(ascending=True)
        elif choice == "2":
            self.employee_list.print_preview(ascending=False)
        elif choice == "3":
            employee_id = ask("请输入工号：")
            emp = self.employee_list.query_by_id(employee_id)
            if emp is None:
                print("未找到该工号的员工。")
            else:
                print(
                    f"姓名：{emp.name} | 工号：{emp.employee_id} | 部门：{emp.department} | "
                    f"积分：{emp.participation_points} | 工龄：{emp.length_of_employment} 个月"
                )
        else:
            print("无效的选项。")

    def configure_rules(self):
        """Interactive prize configuration and confirmation."""
        if self.employee_list.total_count == 0:
            print("请先导入员工名单。")
            return
        while True:
            print("\n当前奖项顺序：")
            prizes = self.configuration.prizes
            if not prizes:
                print("  （暂无奖项）")
            for order, prize in enumerate(prizes, start=1):
                print(f"  {order}. {prize['name']}")
            print("a. 添加奖项   d. 删除奖项   m. 调整奖项顺序   c. 确认规则   b. 返回")
            choice = ask("请选择：").lower()
            if choice == "a":
                self._add_prize()
            elif choice == "d":
                self._delete_prize()
            elif choice == "m":
                self._move_prize()
            elif choice == "c":
                if self._confirm_rules():
                    return
            elif choice == "b":
                return
            else:
                print("无效的选项。")

    def _add_prize(self):
        """Ask for prize details and add it."""
        if self.configuration.total_prizes >= LotteryConfiguration.MAX_PRIZES:
            print(f"最多只能配置 {LotteryConfiguration.MAX_PRIZES} 个奖项。")
            return
        name = ask("奖项名称（需唯一）：")
        quantity_text = ask("奖项数量（正整数）：")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("奖项数量必须为正整数。")
            return
        print("权重规则：")
        for key, rule in WEIGHT_RULE_CHOICES.items():
            print(f"  {key}. {WEIGHT_RULE_LABELS[rule]}")
        rule = WEIGHT_RULE_CHOICES.get(ask("请选择权重规则（1/2/3）："))
        if rule is None:
            print("无效的权重规则。")
            return
        allow_duplicate = is_yes(ask("是否允许重复中奖？(y/n)：").lower())
        try:
            self.configuration.add_prize(name, quantity, rule, allow_duplicate)
        except ConfigurationError as exc:
            print(f"添加失败：{exc}")
            return
        self.draw_done = False
        print("奖项添加成功。")

    def _delete_prize(self):
        """Delete a prize by its order number."""
        index = self._ask_index("请输入要删除的奖项序号：")
        if index is None:
            return
        try:
            self.configuration.remove_prize(index)
            self.draw_done = False
            print("奖项已删除。")
        except ConfigurationError as exc:
            print(f"删除失败：{exc}")

    def _move_prize(self):
        """Move a prize up or down in the draw order."""
        index = self._ask_index("请输入要调整的奖项序号：")
        if index is None:
            return
        direction = ask("向上移动请输入 u，向下移动请输入 d：").lower()
        step = -1 if direction == "u" else 1 if direction == "d" else None
        if step is None:
            print("无效的方向。")
            return
        try:
            self.configuration.move_prize(index, step)
            self.draw_done = False
            print("奖项顺序已调整。")
        except ConfigurationError as exc:
            print(f"调整失败：{exc}")

    def _ask_index(self, prompt):
        """Ask for a 1-based prize number and convert to 0-based index."""
        text = ask(prompt)
        try:
            number = int(text)
        except ValueError:
            print("序号必须为整数。")
            return None
        if not 1 <= number <= self.configuration.total_prizes:
            print("奖项序号无效。")
            return None
        return number - 1

    def _confirm_rules(self):
        """Show the rule summary and ask for confirmation. Returns True when confirmed."""
        if self.configuration.total_prizes == 0:
            print("请至少配置一个奖项。")
            return False
        for line in self.configuration.summary_lines():
            print(line)
        if is_yes(ask("确认以上规则并进入抽奖流程？(y/n)：").lower()):
            self.configuration.confirm()
            print("规则已确认，可以执行抽奖。")
            return True
        print("已取消确认，可继续修改规则。")
        return False

    def execute_draw(self):
        """Run the lottery according to the confirmed configuration."""
        if self.employee_list.total_count == 0:
            print("请先导入员工名单。")
            return
        if not self.configuration.confirmed:
            print("请先配置并确认抽奖规则。")
            return
        results = self.engine.execute_lottery(
            self.employee_list.to_engine_records(),
            self.configuration.to_engine_prizes(),
        )
        self.display.set_results(results)
        self.draw_done = True
        self.display.display_results()

    def show_results(self):
        """Display draw results and the fairness report."""
        if not self.draw_done or not self.display.has_results():
            print("暂无抽奖结果，请先执行抽奖。")
            return
        self.display.display_results()
        self.display.display_fairness_report(self.employee_list.to_engine_records())

    def save_results(self):
        """Save results and fairness report to a TXT file."""
        if not self.draw_done or not self.display.has_results():
            print("暂无抽奖结果，请先执行抽奖。")
            return
        try:
            path = self.display.save_report(self.employee_list.to_engine_records())
        except OSError as exc:
            print(f"保存失败：{exc}")
            return
        print(f"结果已保存至：{path}")


def main():
    """Program entry point."""
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    main()
