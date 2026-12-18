"""Command-line entry point for the Cheng Qingdao District 1 Lottery System."""

import os
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from modules.employee_manager import EmployeeManager, format_employee_row  # noqa: E402
from modules.rule_config import (  # noqa: E402
    RuleConfigurator,
    RuleError,
    WEIGHT_RULE_LABELS,
    MAX_PRIZES,
)
from modules.lottery_engine import LotteryEngine  # noqa: E402
from modules.result_display import ResultDisplay  # noqa: E402
from utils.file_utils import EmployeeImportError  # noqa: E402


MAIN_MENU = """
==========================================================
  成青道一区抽奖系统 / Cheng Qingdao District 1 Lottery System
==========================================================
  1. 导入员工名单 (Import employee list)
  2. 查看名单统计 (View summary statistics)
  3. 预览名单 (Preview top 10 by tenure)
  4. 按工号查询员工 (Query employee by ID)
  5. 配置抽奖规则 (Configure lottery rules)
  6. 执行抽奖 (Run lottery draw)
  7. 查看抽奖结果 (View draw results)
  8. 保存结果为TXT文件 (Save results to TXT)
  0. 退出 (Exit)
----------------------------------------------------------
"""

RULE_MENU = """
---------- 抽奖规则配置 (Lottery Rule Configuration) ----------
  1. 添加奖项 (Add prize)
  2. 查看当前规则 (View current rules)
  3. 调整奖项顺序 (Adjust prize order)
  4. 删除奖项 (Remove prize)
  0. 返回 (Back)
---------------------------------------------------------------
"""


class _ExitRequested(Exception):
    """Raised when standard input is closed."""


class LotteryApp:
    """Interactive command-line controller tying all modules together."""

    def __init__(self):
        self.employee_manager = EmployeeManager()
        self.rule_config = RuleConfigurator()
        self.engine = LotteryEngine()
        self.display = ResultDisplay()
        self.last_results = None

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ask(prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise _ExitRequested()

    def _ask_yes_no(self, prompt):
        answer = self._ask(prompt + " [y/n]: ").lower()
        return answer in ("y", "yes", "是")

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self):
        handlers = {
            "1": self._menu_import,
            "2": self._menu_statistics,
            "3": self._menu_preview,
            "4": self._menu_query,
            "5": self._menu_rules,
            "6": self._menu_run_draw,
            "7": self._menu_view_results,
            "8": self._menu_save_results,
        }
        try:
            while True:
                print(MAIN_MENU)
                choice = self._ask("请选择 (Select): ")
                if choice == "0":
                    print("再见！(Goodbye!)")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("无效选项，请重新输入。(Invalid option.)")
                    continue
                handler()
        except _ExitRequested:
            print("\n输入结束，程序退出。(Input closed, exiting.)")

    # ------------------------------------------------------------------
    # Employee list menus
    # ------------------------------------------------------------------
    def _menu_import(self):
        path = self._ask("请输入员工名单文件路径 (CSV/TXT): ")
        if not path:
            print("未输入文件路径。(No file path entered.)")
            return
        try:
            count = self.employee_manager.import_file(path)
        except EmployeeImportError as exc:
            print(f"导入终止：{exc}")
            return
        print(f"导入成功，共 {count} 条记录。(Import successful: {count} records.)")
        self._print_summary()

    def _print_summary(self):
        lines = self.employee_manager.get_summary_lines()
        if not lines:
            print("尚未导入员工名单。(No employee list imported yet.)")
            return
        for line in lines:
            print(line)

    def _menu_statistics(self):
        self._print_summary()

    def _menu_preview(self):
        if not self.employee_manager.has_employees():
            print("尚未导入员工名单。(No employee list imported yet.)")
            return
        order = self._ask("排序方式: 1=按在职月数降序 2=升序 (Order: 1=desc, 2=asc) [1]: ")
        descending = order != "2"
        records = self.employee_manager.preview(descending=descending)
        label = "降序" if descending else "升序"
        print(f"--- 在职月数{label} 前{len(records)}条 (Top {len(records)} by tenure, {label}) ---")
        for index, employee in enumerate(records, start=1):
            print(format_employee_row(index, employee))

    def _menu_query(self):
        if not self.employee_manager.has_employees():
            print("尚未导入员工名单。(No employee list imported yet.)")
            return
        employee_id = self._ask("请输入工号 (Employee ID): ")
        employee = self.employee_manager.find_by_id(employee_id)
        if employee is None:
            print("未找到该工号的员工。(Employee not found.)")
            return
        print(format_employee_row(1, employee))

    # ------------------------------------------------------------------
    # Rule configuration menus
    # ------------------------------------------------------------------
    def _menu_rules(self):
        while True:
            print(RULE_MENU)
            for line in self.rule_config.get_summary_lines():
                print(line)
            choice = self._ask("请选择 (Select): ")
            if choice == "0":
                return
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                continue
            elif choice == "3":
                self._move_prize()
            elif choice == "4":
                self._remove_prize()
            else:
                print("无效选项。(Invalid option.)")

    def _add_prize(self):
        if self.rule_config.prize_count >= MAX_PRIZES:
            print(f"最多只能设置{MAX_PRIZES}个奖项。(Maximum {MAX_PRIZES} prizes.)")
            return
        name = self._ask("奖项名称 (Prize name): ")
        quantity_text = self._ask("奖项数量 (Quantity, positive integer): ")
        print("权重规则 (Weight rule):")
        print("  1. 均匀加权 (Uniform weighting)")
        print("  2. 积分加权 (Points-based weighting)")
        print("  3. 在职时长加权 (Tenure-based weighting)")
        rule_choice = self._ask("请选择 (Select) [1-3]: ")
        rule_map = {"1": "equal", "2": "score", "3": "tenure"}
        weight_rule = rule_map.get(rule_choice)
        allow_duplicate = self._ask_yes_no("是否允许重复中奖 (Allow repeated wins)?")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("数量必须为正整数。(Quantity must be a positive integer.)")
            return
        if weight_rule is None:
            print("无效的权重规则。(Invalid weight rule.)")
            return
        try:
            self.rule_config.add_prize(name, quantity, weight_rule, allow_duplicate)
        except RuleError as exc:
            print(f"添加失败：{exc}")
            return
        print(f"奖项已添加 (Prize added): {name.strip()} [{WEIGHT_RULE_LABELS[weight_rule]}]")

    def _move_prize(self):
        index = self._read_prize_index()
        if index is None:
            return
        direction = self._ask("移动方向: u=上移 d=下移 (Direction: u=up, d=down): ").lower()
        if direction not in ("u", "d"):
            print("无效方向。(Invalid direction.)")
            return
        if self.rule_config.move_prize(index, -1 if direction == "u" else 1):
            print("顺序已调整。(Order updated.)")
        else:
            print("无法移动到该位置。(Cannot move further in that direction.)")

    def _remove_prize(self):
        index = self._read_prize_index()
        if index is None:
            return
        self.rule_config.remove_prize(index)
        print("奖项已删除。(Prize removed.)")

    def _read_prize_index(self):
        if self.rule_config.prize_count == 0:
            print("当前没有奖项。(No prizes configured.)")
            return None
        text = self._ask("请输入奖项序号 (Prize number): ")
        try:
            number = int(text)
        except ValueError:
            print("序号无效。(Invalid number.)")
            return None
        if not 1 <= number <= self.rule_config.prize_count:
            print("序号超出范围。(Number out of range.)")
            return None
        return number - 1

    # ------------------------------------------------------------------
    # Draw and results menus
    # ------------------------------------------------------------------
    def _menu_run_draw(self):
        if not self.employee_manager.has_employees():
            print("请先导入员工名单。(Please import an employee list first.)")
            return
        if self.rule_config.prize_count == 0:
            print("请先配置抽奖规则。(Please configure lottery rules first.)")
            return

        print("\n----- 抽奖规则摘要 (Rule Summary) -----")
        for line in self.rule_config.get_summary_lines():
            print(line)
        if self.rule_config.has_repeat_winner_risk():
            print("警告：存在重复中奖风险，同一员工可能获得多个奖项。")
            print("Warning: there is a risk of repeated winners across prizes.")

        if not self._ask_yes_no("确认开始抽奖 (Confirm and start the draw)?"):
            print("已取消抽奖。(Draw cancelled.)")
            return

        employees = self.employee_manager.employees
        prizes = self.rule_config.get_prizes()
        self.last_results = self.engine.execute_lottery(employees, prizes)
        self.display.set_results(self.last_results)
        print("\n抽奖完成。(Draw completed.)")
        self.display.display_results()
        self.display.display_fairness_report(employees)

    def _menu_view_results(self):
        if self.last_results is None:
            print("尚无抽奖结果。(No draw results yet.)")
            return
        self.display.set_results(self.last_results)
        self.display.display_results()
        self.display.display_fairness_report(self.employee_manager.employees)

    def _menu_save_results(self):
        if self.last_results is None:
            print("尚无抽奖结果可保存。(No draw results to save.)")
            return
        self.display.set_results(self.last_results)
        path = self.display.save_report(self.employee_manager.employees)
        print(f"结果已保存至 (Saved to): {path}")


def main():
    app = LotteryApp()
    app.run()


if __name__ == "__main__":
    main()
